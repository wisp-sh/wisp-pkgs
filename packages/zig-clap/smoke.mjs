import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const api = await import(pathToFileURL(process.argv[2]));
const parse = args => JSON.parse(api.parse(args));
const expected = {help:1, verbose:3, count:-42, name:'λ 世界 🦀',positionals:['a.txt','--literal','']};
assert.deepEqual(parse(['-hvvv','--count=-42','--name','λ 世界 🦀','a.txt','--','--literal','']),expected);
assert.deepEqual(parse([]),{help:0,verbose:0,count:null,name:null,positionals:[]});
assert.equal(parse(['--missing']).error,'InvalidArgument');
assert.equal(parse(['-n']).error,'MissingValue');
assert.equal(parse(['--help=yes']).error,'DoesntTakeValue');
assert.equal(parse(['-n','fish']).error,'InvalidCharacter');
assert.equal(parse(['-n','2147483648']).error,'Overflow');
assert.equal(parse(Array(257).fill('file')).error,'TooManyArguments');
for(let i=0;i<150;i++) {
  assert.deepEqual(parse(['-vv','-n'+i,'--name=quote"\\\n'+i,'文件'+i]),{help:0,verbose:2,count:i,name:'quote"\\\n'+i,positionals:['文件'+i]});
  assert.equal(parse(['--unknown']).error,'InvalidArgument');
}
console.log(JSON.stringify({passed:true,callerSuppliedArgv:true,unicode:true,errors:6,repeatedCalls:300,upstreamStyleVectors:['chained flags','assignment','attached short value','end of options']}));
