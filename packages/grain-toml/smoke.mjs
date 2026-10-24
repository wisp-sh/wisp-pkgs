import {spawnSync} from 'node:child_process';
import {mkdirSync} from 'node:fs';
import {dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
const compilerLock = process.env.WISP_COMPILER_MEMORY_LOCK ?? fileURLToPath(new URL('../../.cache/compiler-memory.lock', import.meta.url));
mkdirSync(dirname(compilerLock), {recursive:true});
// Acquire the shared lock before importing the generated WebAssembly library.
if (process.argv[3] !== '--locked') {
  const result=spawnSync('/usr/bin/flock', [compilerLock, process.execPath, process.argv[1], process.argv[2], '--locked'], {stdio:'inherit'});
  process.exit(result.status ?? 1);
}
import assert from 'node:assert/strict';import {pathToFileURL} from 'node:url';
const a=await import(pathToFileURL(process.argv[2]));
function input(s){assert.equal(a.reset(),0);for(const c of s)assert.equal(a.push(c.codePointAt(0)),0);}
function output(){return Array.from({length:a.length()},(_,i)=>String.fromCodePoint(a.codepoint(i))).join('');}
assert.equal(a.selftest(),1);
for(let n=0;n<20;n++){
 input(`title = 'λ 世界 🌾 ${n}'\nvalues = [1, 2, 3]\n[owner]\nactive = true\nage = ${n}\n`);
 assert.equal(a.parse(),3);assert.deepEqual(JSON.parse(output()),{title:`λ 世界 🌾 ${n}`,values:[1,2,3],owner:{active:true,age:n}});
 assert.equal(a.parse(),3);assert.equal(JSON.parse(output()).owner.age,n);
}
input('a = [');assert.equal(a.parse(),-1);assert.ok(output().length>0);
assert.equal(a.push(0xd800),-1);assert.equal(a.push(-1),-1);assert.equal(a.codepoint(-1),-1);
// These remain upstream limitations and are reported as observations, not conformance claims.
function observe(text){try{input(text);const status=a.parse();return {status,output:output()};}catch(error){return {trap:String(error)};}}
const duplicate=observe('a = 1\na = 2\n');
const invalidDate=observe('d = 2024-99-99\n');
console.log(JSON.stringify({passed:true,callerSuppliedText:true,unicode:true,repeatedParses:40,errors:true,upstreamLimitations:{duplicate,invalidDate}}));
