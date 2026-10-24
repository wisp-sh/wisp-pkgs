#!/usr/bin/env node
// Usage: node smoke.mjs <package-dir|node.js> [cases.json] [observations.json]
//        node smoke.mjs <package-dir|node.js> [cases.json] --output observations.json
// Run under the parent's runtime lock, never during compilation.
// Cases are an array of {name, request, expect}. diagnosticCodes is an exact
// ordered list; diagnosticPositions is an ordered list of diagnostic subsets.
// emittedFiles is the complete map of added/changed files, with exact text.
// Node's original in-memory API is case sensitive; caseSensitive:false is
// rejected rather than silently ignored. JSON stdout is the full report.
// errorCount counts failed requests plus setup/output errors, not TS errors.

import assert from "node:assert/strict";
import { readFile, stat, writeFile } from "node:fs/promises";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const repeatCycles = 12;
const errorCaseName = "diagnostics-and-emit";
const cleanCaseName = "clean-strict";
const ownDirectory = dirname(fileURLToPath(import.meta.url));

function argumentsOf(argv) {
    const positional = [];
    let output;
    for (let i = 0; i < argv.length; i++) {
        if (argv[i] === "--output") {
            assert.equal(output, undefined, "duplicate --output");
            output = argv[++i];
            assert.ok(output && !output.startsWith("--"), "--output requires a path");
        } else {
            assert.ok(!argv[i].startsWith("--"), `unknown option ${argv[i]}`);
            positional.push(argv[i]);
        }
    }
    assert.ok(positional.length >= 1 && positional.length <= 3,
        "usage: node smoke.mjs <package-dir|node.js> [cases.json] [output.json|--output path]");
    assert.ok(!(output && positional[2]), "specify only one output path");
    return {
        apiPath: resolve(positional[0]),
        casesPath: resolve(positional[1] ?? join(ownDirectory, "runtime-cases.json")),
        outputPath: output || positional[2] ? resolve(output ?? positional[2]) : undefined,
    };
}

// Stable plain objects make observations directly comparable with another host.
function normalize(value) {
    if (value instanceof Map) return normalize(Object.fromEntries(value));
    if (Array.isArray(value)) return value.map(normalize);
    if (value && typeof value === "object") {
        return Object.fromEntries(Object.keys(value).sort()
            .filter(key => value[key] !== undefined)
            .map(key => [key, normalize(value[key])]));
    }
    return value;
}

function assertSubset(actual, expected, label) {
    if (expected && typeof expected === "object" && !Array.isArray(expected)) {
        assert.ok(actual && typeof actual === "object", `${label}: missing object`);
        for (const [key, value] of Object.entries(expected)) {
            assert.ok(Object.hasOwn(actual, key), `${label}.${key}: missing field`);
            assertSubset(actual[key], value, `${label}.${key}`);
        }
    } else {
        assert.deepEqual(actual, expected, label);
    }
}

function validateCases(cases) {
    assert.ok(Array.isArray(cases) && cases.length > 0, "cases must be a nonempty array");
    const names = new Set();
    for (const { name, request, expect } of cases) {
        assert.ok(typeof name === "string" && name && !names.has(name), "case names must be unique");
        names.add(name);
        assert.ok(request && request.cwd?.startsWith("/"), `${name}: absolute cwd required`);
        assert.ok(Array.isArray(request.args) && request.args.every(arg => typeof arg === "string"),
            `${name}: args must be strings`);
        assert.ok(request.files && !Array.isArray(request.files) && typeof request.files === "object",
            `${name}: files object required to prevent real-filesystem access`);
        for (const [path, text] of Object.entries(request.files)) {
            assert.ok(path.startsWith("/") && typeof text === "string", `${name}: absolute text file required`);
        }
        assert.ok(["text", "json"].includes(request.diagnostics), `${name}: diagnostics must be text or json`);
        assert.ok(request.caseSensitive === undefined || request.caseSensitive === true,
            `${name}: original Node memory API only supports caseSensitive:true`);
        assert.ok(Number.isInteger(expect?.exitCode), `${name}: integer exitCode required`);
    }
    assert.ok(names.has(errorCaseName) && names.has(cleanCaseName), "repeat cases are missing");
}

function checkResult(result, request, expected) {
    assert.equal(result.exitCode, expected.exitCode, "exitCode");
    for (const field of ["stdout", "stderr"]) {
        if (Object.hasOwn(expected, field)) assert.equal(result[field], expected[field], field);
    }
    if (expected.diagnosticCodes !== undefined) {
        assert.deepEqual(result.diagnostics.map(d => d.code), expected.diagnosticCodes, "diagnosticCodes");
    }
    if (expected.diagnosticPositions !== undefined) {
        assert.equal(result.diagnostics.length, expected.diagnosticPositions.length, "diagnosticPositions length");
        expected.diagnosticPositions.forEach((position, i) =>
            assertSubset(result.diagnostics[i], position, `diagnosticPositions[${i}]`));
    }
    if (expected.emittedFiles !== undefined) {
        assert.deepEqual(result.emittedFiles, normalize(expected.emittedFiles), "emittedFiles");
        assert.deepEqual(result.files, normalize({ ...request.files, ...expected.emittedFiles }),
            "complete files map: inputs must survive and other requests must not leak files");
    }
}

function errorOf(error) {
    return normalize({ name: error?.name ?? "Error", message: String(error?.message ?? error), stderr: error?.stderr });
}

async function main() {
    const report = {
        schemaVersion: 1,
        caseCount: 0,
        repeatCycles,
        plannedRequestCount: 0,
        requestCount: 0,
        completedRequestCount: 0,
        passedRequestCount: 0,
        errorCount: 0,
        errors: [],
        observations: [],
    };
    let options;
    try {
        options = argumentsOf(process.argv.slice(2));
        if ((await stat(options.apiPath)).isDirectory()) options.apiPath = join(options.apiPath, "node.js");
        assert.ok(![options.apiPath, options.casesPath, fileURLToPath(import.meta.url)].includes(options.outputPath),
            "output must not overwrite the API, case data or driver");
        const cases = JSON.parse(await readFile(options.casesPath, "utf8"));
        validateCases(cases);
        Object.assign(report, {
            apiPath: options.apiPath,
            casesPath: options.casesPath,
            caseCount: cases.length,
            plannedRequestCount: cases.length + repeatCycles * 3,
        });
        const { tsc, loadModule } = await import(pathToFileURL(options.apiPath).href);
        assert.equal(typeof tsc, "function", "API must export tsc");
        assert.equal(typeof loadModule, "function", "API must export loadModule");
        const compiledModule = await loadModule();
        const baselines = new Map();

        async function run(testCase, phase, cycle, step) {
            const { name, expect } = testCase;
            const request = structuredClone(testCase.request);
            const callerFiles = structuredClone(request.files);
            const observation = { requestNumber: ++report.requestCount, caseName: name, phase, cycle, step };
            try {
                // tsc creates a new worker/instance per call and caches only the
                // compiled module. Never pass results.files into another request.
                const actual = await tsc([...request.args], {
                    cwd: request.cwd,
                    files: callerFiles,
                    diagnostics: request.diagnostics,
                    env: { ...request.env },
                });
                report.completedRequestCount++;
                assert.ok(actual.files instanceof Map, "in-memory tsc must return a files Map");
                if (request.diagnostics === "json") {
                    assert.ok(Array.isArray(actual.diagnostics), "JSON diagnostics must be an array");
                }
                const files = normalize(actual.files);
                const emittedFiles = Object.fromEntries(Object.entries(files)
                    .filter(([path, text]) => !Object.hasOwn(request.files, path) || request.files[path] !== text));
                observation.result = normalize({
                    exitCode: actual.exitCode,
                    stdout: actual.stdout,
                    stderr: actual.stderr,
                    diagnostics: actual.diagnostics ?? [],
                    files,
                    emittedFiles,
                });
                // Text mode does not return structured diagnostics. Its count
                // is unknown here, rather than zero just because the array is absent.
                observation.diagnosticErrorCount = request.diagnostics === "json"
                    ? observation.result.diagnostics.filter(d => d.category === 1).length
                    : null;
                checkResult(observation.result, request, expect);
                assert.deepEqual(callerFiles, request.files, "tsc must not mutate caller input files");
                assert.equal(await loadModule(), compiledModule, "compiled module must stay cached");
                if (phase === "cases") baselines.set(name, observation.result);
                else {
                    assert.ok(baselines.has(name), "no passing initial result for repeat comparison");
                    assert.deepEqual(observation.result, baselines.get(name), "repeat result differs from initial result");
                }
                observation.passed = true;
                report.passedRequestCount++;
            } catch (error) {
                observation.passed = false;
                observation.error = errorOf(error);
                report.errorCount++;
            }
            report.observations.push(observation);
        }

        for (const testCase of cases) await run(testCase, "cases");
        const errorCase = cases.find(testCase => testCase.name === errorCaseName);
        const cleanCase = cases.find(testCase => testCase.name === cleanCaseName);
        for (let cycle = 1; cycle <= repeatCycles; cycle++) {
            await run(errorCase, "repeat", cycle, "error-before");
            await run(cleanCase, "repeat", cycle, "clean");
            await run(errorCase, "repeat", cycle, "error-after");
        }
    } catch (error) {
        report.errors.push(errorOf(error));
        report.errorCount++;
    }
    if (options?.outputPath) {
        try {
            await writeFile(options.outputPath, JSON.stringify(report, null, 2) + "\n");
        } catch (error) {
            report.errors.push(errorOf(error));
            report.errorCount++;
        }
    }
    await new Promise((done, reject) => {
        process.stdout.write(JSON.stringify(report, null, 2) + "\n", error => error ? reject(error) : done());
    });
    process.exitCode = report.errorCount ? 1 : 0;
}

await main();
