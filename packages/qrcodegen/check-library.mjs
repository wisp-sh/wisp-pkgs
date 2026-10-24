import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdir, readFile, writeFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';

const api = await import(pathToFileURL(process.argv[2]));
const fixtures = JSON.parse(await readFile(process.argv[3], 'utf8'));
const output = process.argv[4];
await mkdir(output, {recursive: true});
assert.equal(api.smoke(), 42);

function verifySvg(svg, test) {
  assert.equal(typeof svg, 'string');
  const extent = test.size + test.quietZone * 2;
  const head = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${extent} ${extent}" shape-rendering="crispEdges"><rect width="100%" height="100%" fill="white"/><path d="`;
  const tail = '" fill="black"/></svg>';
  assert.ok(svg.startsWith(head) && svg.endsWith(tail), test.name + ' SVG structure');
  const path = svg.slice(head.length, -tail.length);
  const matrix = Array(test.size * test.size).fill('0');
  let consumed = 0;
  for (const match of path.matchAll(/M(\d+),(\d+)h1v1h-1z/g)) {
    assert.equal(match.index, consumed, test.name + ' unexpected SVG command');
    consumed += match[0].length;
    const x = Number(match[1]) - test.quietZone;
    const y = Number(match[2]) - test.quietZone;
    assert.ok(x >= 0 && x < test.size && y >= 0 && y < test.size, test.name + ' quiet zone');
    assert.equal(matrix[y * test.size + x], '0', test.name + ' duplicate module');
    matrix[y * test.size + x] = '1';
  }
  assert.equal(consumed, path.length, test.name + ' invalid path tail');
  assert.equal(matrix.join(''), test.rows.join(''), test.name + ' Python reference matrix');
  assert.equal(createHash('sha256').update(matrix.join('')).digest('hex'), test.matrixSha256);
}

let calls = 0;
const observed = [];
for (const test of fixtures.cases) {
  const svg = api.generateSvg(test.text, test.level, test.quietZone);
  calls++;
  verifySvg(svg, test);
  await writeFile(`${output}/${test.name}.svg`, svg);
  observed.push({name: test.name, size: test.size, matrixSha256: test.matrixSha256});
}
function verifyError(test) {
  assert.throws(() => api.generateSvg(test.text, test.level, test.quietZone),
    error => error.payload === test.error, test.name);
  calls++;
}
for (const test of fixtures.errors) verifyError(test);

// Mix successes with errors in one component instance. Reuse exact reference
// outputs after both paths so stale result pointers and missing frees fail.
const repeated = fixtures.cases.filter(test => test.size <= 41);
for (let round = 0; round < 40; round++) {
  for (const test of repeated) {
    verifySvg(api.generateSvg(test.text, test.level, test.quietZone), test);
    calls++;
  }
  verifyError(fixtures.errors[round % fixtures.errors.length]);
}
assert.throws(() => api.generateSvg('test', 'invalid', 4));
const eccSizes = fixtures.cases.filter(test => test.name.startsWith('exact-ecc-')).map(test => test.size);
assert.ok(new Set(eccSizes).size >= 3, 'ECC control affects symbol size');
assert.notEqual(fixtures.cases.find(test => test.name === 'composed').matrixSha256,
  fixtures.cases.find(test => test.name === 'decomposed').matrixSha256, 'UTF-8 bytes are preserved');
console.log(JSON.stringify({smoke: 42, referenceCases: observed, errorCases: fixtures.errors.length,
  sameInstanceCalls: calls, repeatedRounds: 40, invalidEnum: true, eccSizes,
  svgQuietZones: [0, 4, 32], unicode: true, capacityBoundaries: true}));
