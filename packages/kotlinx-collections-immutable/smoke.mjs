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
assert.equal(a.selftest(),1);
for(let round=0;round<8;round++) {
 a.reset();let h=a.listnew();const empty=h;
 for(let i=0;i<150;i++)h=a.listadd(h,i-77);
 assert.equal(a.listsize(empty),0);assert.equal(a.listsize(h),150);
 const updated=a.listset(h,99,1234+round);
 assert.equal(a.listget(h,99),22);assert.equal(a.listget(updated,99),1234+round);
 let m=a.mapnew();const em=m;
 for(let i=0;i<120;i++)m=a.mapput(m,i*32,-i-round);
 const changed=a.mapput(m,64,42);const removed=a.mapremove(changed,32);
 assert.equal(a.mapsize(em),0);assert.equal(a.mapsize(m),120);assert.equal(a.mapget(m,64),-2-round);
 assert.equal(a.mapget(changed,64),42);assert.equal(a.maphas(removed,32),0);assert.equal(a.maphas(changed,32),1);
 assert.equal(a.listadd(-1,0),-1);assert.equal(a.listset(h,150,0),-1);assert.equal(a.mapsize(-1),-1);
}
console.log(JSON.stringify({passed:true,callerSuppliedIntegers:true,snapshots:true,listTrie:true,mapTrie:true,repeatedCalls:true,builders:true}));
