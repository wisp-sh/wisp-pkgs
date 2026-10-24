import assert from 'node:assert/strict';
import { readFile, writeFile } from 'node:fs/promises';
import { generateSvg } from '@wisp/qrcodegen';
import { compress, decompress } from '@wisp/zstd';

const text = 'https://www.nayuki.io/page/qr-code-generator-library';
if (process.argv[2] === 'prepare') {
  const svg = generateSvg(text, 'medium', 4);
  const payload = new TextEncoder().encode(svg);
  const frame = compress(payload, 3);
  assert.deepEqual(decompress(frame, payload.length), payload);
  await writeFile('example.svg', svg);
  await writeFile('node.zst', frame);
  console.log(JSON.stringify({ svgBytes: payload.length, compressedBytes: frame.length }));
} else if (process.argv[2] === 'verify') {
  const expected = await readFile('example.svg');
  const rustFrame = await readFile('rust.zst');
  assert.deepEqual(Buffer.from(decompress(rustFrame, expected.length)), expected);
  assert.equal(await readFile('rust.svg', 'utf8'), generateSvg(text, 'medium', 4));
  console.log(JSON.stringify({ rustFrameDecodedByNode: true, identicalSvg: true }));
} else {
  throw new Error('Use prepare or verify');
}
