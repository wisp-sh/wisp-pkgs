import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const api=await import(pathToFileURL(process.argv[2]));
const missing=-(1n<<63n);
api.reset();
assert.equal(api.dequePopFront(),missing);assert.equal(api.dictGet(0),missing);
const deque=[]; const dictionary=new Map();
for(let i=0;i<1800;i++) {
  const v=(i*7919%65536)-32768;
  if(i%3===0){deque.unshift(v);assert.equal(api.dequePushFront(v),deque.length);}
  else {deque.push(v);assert.equal(api.dequePushBack(v),deque.length);}
  if(i%4===0){const expected=deque.shift();assert.equal(api.dequePopFront(),expected===undefined?missing:BigInt(expected));}
  if(i%7===0){const expected=deque.pop();assert.equal(api.dequePopBack(),expected===undefined?missing:BigInt(expected));}
  if(deque.length){const index=i%deque.length;assert.equal(api.dequeGet(index),BigInt(deque[index]));}
  else assert.equal(api.dequeGet(0),missing);
  assert.equal(api.dequeGet(deque.length),missing);
  const k=i%317;const old=dictionary.get(k);dictionary.set(k,v);
  assert.equal(api.dictSet(k,v),old===undefined?missing:BigInt(old));
  if(i%11===0){const key=(k+70)%317;const old=dictionary.get(key);dictionary.delete(key);assert.equal(api.dictRemove(key),old===undefined?missing:BigInt(old));}
  assert.equal(api.dequeCount(),deque.length);assert.equal(api.dictCount(),dictionary.size);
  assert.equal(api.dictGet(k),BigInt(dictionary.get(k)));
  if(i%20===0){assert.equal(api.copyCheck(v),1);assert.equal(api.dequeCount(),deque.length);assert.equal(api.dictCount(),dictionary.size);}
}
assert.deepEqual(Array.from({length:dictionary.size},(_,i)=>Number(api.dictKeyAt(i))),Array.from(dictionary.keys()));
assert.equal(api.dictKeyAt(dictionary.size),missing);
while(deque.length) assert.equal(api.dequePopFront(),BigInt(deque.shift()));
assert.equal(api.dequePopBack(),missing);
for(const value of [-2147483648,2147483647]){api.dequePushBack(value);assert.equal(api.dequePopBack(),BigInt(value));api.dictSet(value,value);assert.equal(api.dictGet(value),BigInt(value));}
api.reset();assert.equal(api.dictCount(),0);assert.equal(api.dequeCount(),0);
console.log(JSON.stringify({passed:true,callerSuppliedValues:true,model:'independent JavaScript Array/Map',iterations:1800,orderedDictionary:true,copyOnWrite:true,emptyAndBounds:true}));
