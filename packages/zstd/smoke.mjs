import assert from 'node:assert/strict';
import { readFile, writeFile } from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
const api = await import(pathToFileURL(process.argv[2]));
const directory = process.argv[3];
const metadata = JSON.parse(await readFile(`${directory}/fixtures.json`, 'utf8'));
let calls = 0;
const bytesEqual = (actual, expected) => assert.deepEqual(Buffer.from(actual), Buffer.from(expected));
const fails = (fn, pattern) => {
  assert.throws(fn, error => typeof error.payload === 'string' && (!pattern || pattern.test(error.payload)));
  calls++;
};
for (const fixture of metadata.fixtures) {
  const raw = await readFile(`${directory}/${fixture.raw}`);
  const hostFrame = await readFile(`${directory}/${fixture.frame}`);
  bytesEqual(api.decompress(hostFrame, raw.length), raw); calls++;
  const compressed = api.compress(raw, 3); calls++;
  bytesEqual(api.decompress(compressed, raw.length), raw); calls++;
  await writeFile(`${directory}/guest-${fixture.name}.zst`, compressed);
  if (raw.length) fails(() => api.decompress(hostFrame, raw.length - 1));
  fails(() => api.decompress(hostFrame.subarray(0, hostFrame.length - 1), raw.length));
  const corrupt = Uint8Array.from(hostFrame);
  corrupt[corrupt.length - 1] ^= 1;
  fails(() => api.decompress(corrupt, raw.length));
  fails(() => api.decompress(Buffer.concat([hostFrame, hostFrame]), raw.length), /exactly one frame/);
  fails(() => api.decompress(Buffer.concat([hostFrame, Buffer.from([0])]), raw.length), /exactly one frame/);
}
const data = Buffer.from('reusable binary API\0λ'.repeat(100));
for (let round = 0; round < 40; round++) {
  const level = [-5, 0, 1, 3, 9, 19][round % 6];
  const compressed = api.compress(data, level); calls++;
  bytesEqual(api.decompress(compressed, data.length), data); calls++;
  fails(() => api.compress(data, round % 2 ? -6 : 20), /level must be/);
}
for (const bad of [Buffer.alloc(0), Buffer.from([1, 2, 3]), Buffer.from('not a frame')]) {
  fails(() => api.decompress(bad, 1024), /expected one standard/);
}
const limit = 8 * 1024 * 1024;
const maximum = new Uint8Array(limit);
maximum.fill(42);
const maximumFrame = api.compress(maximum, 1); calls++;
bytesEqual(api.decompress(maximumFrame, limit), maximum); calls++;
fails(() => api.compress(new Uint8Array(limit + 1), 1), /input exceeds/);
fails(() => api.decompress(new Uint8Array(9 * 1024 * 1024 + 1), limit), /frame exceeds/);
fails(() => api.decompress(maximumFrame, limit + 1), /max-output exceeds/);
fails(() => api.compress(maximum, 19), /codec workspace/);
bytesEqual(api.decompress(api.compress(data, 3), data.length), data); calls += 2;
console.log(JSON.stringify({ passed: true, calls, hostFixtures: metadata.fixtures.length,
  levels: [-5, 0, 1, 3, 9, 19], binary: true, empty: true, sizeLimits: true,
  corruptFrames: true, truncatedFrames: true, unknownContentSizes: true,
  workspaceExhaustion: true, recovery: true }));
