import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const api = await import(pathToFileURL(process.argv[2]));
assert.equal(api.smoke(), 42);
for (let i=0; i<100; ++i) {
  assert.deepEqual(JSON.parse(api.query('CREATE TABLE t(v INTEGER); INSERT INTO t VALUES(20),(22); SELECT sum(v) AS total FROM t;')), {rows:[{total:'42'}],changes:2});
  assert.deepEqual(JSON.parse(api.query("SELECT 'λ and \"quotes\"' AS text, NULL AS missing;")), {rows:[{text:'λ and "quotes"',missing:null}],changes:0});
}
assert.deepEqual(JSON.parse(api.query('SELECT * FROM missing;')), {error:'no such table: missing'});
const cases = JSON.parse(await readFile(new URL('./query_cases.json', import.meta.url), 'utf8'));
for (const test of cases) {
  const raw = api.query(test.sql);
  assert.deepEqual(JSON.parse(raw), test.expected, test.name);
  if (test.rawContains) assert.ok(raw.includes(test.rawContains), test.name + ' escape');
}
for (let i=0; i<20; ++i) {
  assert.deepEqual(JSON.parse(api.query('')), {rows:[],changes:0});
  assert.deepEqual(JSON.parse(api.query('SELECT 1 AS n;')), {rows:[{n:'1'}],changes:0});
}
console.log(JSON.stringify({smoke:42, repeatedCalls:240, unicode:true, sqlErrors:true, edgeCases:cases.length, emptyInputRepeatedCalls:20}));
