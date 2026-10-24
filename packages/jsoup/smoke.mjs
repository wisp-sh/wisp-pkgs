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
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const api=await import(pathToFileURL(process.argv[2]));
function input(slot,s) { assert.equal(api.reset(slot),0); for(const c of s) assert.equal(api.push(slot,c.codePointAt(0)),0); }
function output() { return Array.from({length:api.length()},(_,i)=>String.fromCodePoint(api.codepoint(i))).join(''); }
for(let n=0;n<30;n++) {
  input(0,`<ul><li class=x>λ &amp; 世界<li>skip<li class=x>🌾 ${n}</ul>`); input(1,'ul > li.x');
  assert.equal(api.select(),2); assert.equal(output(),`λ & 世界\n🌾 ${n}`);
  input(1,'li:nth-child(2)'); assert.equal(api.select(),1); assert.equal(output(),'skip');
  input(1,'missing'); assert.equal(api.select(),0); assert.equal(output(),'');
}
const emptyTextCases=[
  ['leading','<p></p><p>x</p>',2,'\nx'],
  ['middle','<p>a</p><p></p><p>b</p>',3,'a\n\nb'],
  ['trailing','<p>x</p><p></p>',2,'x\n'],
  ['all-empty','<p></p><p></p>',2,'\n'],
];
for(let n=0;n<2;n++) {
  for(const [name,html,count,text] of emptyTextCases) {
    input(0,html); input(1,'p');
    assert.equal(api.select(),count,`${name}: match count`);
    assert.equal(output(),text,`${name}: selection text`);
  }
}
input(1,'['); assert.equal(api.select(),-1); assert.ok(output().length>0);
assert.equal(api.push(0,0xd800),-1);assert.equal(api.codepoint(-1),-1);
console.log(JSON.stringify({passed:true,repeatedSelections:98,callerSuppliedText:true,unicode:true,htmlRepair:true,errors:true,emptyTextMatches:emptyTextCases.map(([name])=>name),emptyTextRepetitions:2}));
