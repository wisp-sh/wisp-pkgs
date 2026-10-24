import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const api=await import(pathToFileURL(process.argv[2]));
const generic = s => JSON.parse(api.roundtrip(s));
const typed = s => JSON.parse(api.typedRoundtrip(s));
const obj={name:'λ 世界 🦀',values:[-2147483648,0,42,2147483647],enabled:true};
assert.deepEqual(typed(JSON.stringify(obj)),obj);
assert.deepEqual(typed('{}'),{name:'',values:[],enabled:false});
assert.deepEqual(typed(JSON.stringify({...obj,ignored:{deep:[1,2,3]}})),obj);
for(const val of [null,true,false,0,-42,1.25,'hello\n\t"\\\u0000世界🦀',[],{},[1,{a:[null,false]}],obj]) assert.deepEqual(generic(JSON.stringify(val)),val);
assert.deepEqual(generic('"\\uD83E\\uDD80"'),'🦀');
assert.ok(generic('{"broken":').error);
assert.ok(typed('{"values":["fish"]}').error);
assert.ok(generic('[1,2').error);
for(let i=0;i<200;i++) {
 const x={name:'name '+i+' λ',values:[i,i===0?0:-i,42],enabled:i%2===0};
 assert.deepEqual(typed(JSON.stringify(x)),x);
 assert.deepEqual(generic(JSON.stringify({i,nested:[x,null,'\\"\n']})),{i,nested:[x,null,'\\"\n']});
 assert.ok(generic('{').error);
}
console.log(JSON.stringify({passed:true,callerSuppliedText:true,typedObject:true,unicode:true,errorRecovery:true,repeatedCalls:600}));
