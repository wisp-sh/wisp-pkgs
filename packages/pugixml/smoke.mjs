import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const api = await import(pathToFileURL(process.argv[2]));
assert.equal(api.smoke(), 42);
for (let i=0; i<100; ++i) {
  assert.equal(api.select('<items><item n="20"/><item n="22"/></items>', '/items/item[@n > 20]'), '<item n="22"/>');
  assert.equal(api.select('<root><name>λ</name><name>世界</name></root>', '/root/name/text()'), 'λ\n世界');
  assert.equal(api.select('<root/>', '/missing'), '');
}
assert.equal(api.select('<root>', '/'), 'Start-end tags mismatch');
assert.equal(api.select('<root/>', '['), 'Unrecognized node test');
console.log(JSON.stringify({smoke:42, repeatedCalls:300, unicode:true, emptySelection:true, errors:true}));
