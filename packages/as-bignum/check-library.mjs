import assert from 'node:assert/strict';
import { calculate, checked, parse, decimal } from './library/node/index.js';
const mask=(1n<<64n)-1n;
assert.deepEqual(calculate(0,mask,0n,1n,0n),[0n,1n]);
assert.deepEqual(checked(2,17n,0n,19n,0n),[323n,0n]);
assert.equal(decimal(mask,mask),'340282366920938463463374607431768211455');
assert.deepEqual(parse('18446744073709551616'),[0n,1n]);
for(let i=0n;i<100n;i++) {
  assert.equal(decimal(i,1n),(i+(1n<<64n)).toString());
  assert.deepEqual(parse((i+(1n<<64n)).toString()),[i,1n]);
}
// Compare arbitrary caller-supplied limbs with independent host BigInt arithmetic.
for(let i=1n;i<=100n;i++) {
 const a=(i<<90n)+(i*7919n), b=(i<<32n)+97n;
 const limbs=n=>[n&mask,(n>>64n)&mask];
 for(const [op,n] of [[0,(a+b)&((1n<<128n)-1n)],[1,a-b],[2,(a*b)&((1n<<128n)-1n)],[3,a/b],[4,a%b]]) {
  assert.deepEqual(calculate(op,...limbs(a),...limbs(b)),limbs(n));
 }
}
// Checked arithmetic aborts the instance. Test it after all reusable calls.
assert.throws(()=>checked(0,mask,mask,1n,0n));
console.log('as-bignum: full-width arithmetic, checked overflow, decimal, 100 repeated conversions passed');
