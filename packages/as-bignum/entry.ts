import { u128 } from './upstream/assembly/integer/u128';
import { u128Safe } from './upstream/assembly/integer/safe/u128';
const RETURN_AREA: usize = memory.data(16, 8);
function result(n: u128): usize {
  store<u64>(RETURN_AREA, n.lo); store<u64>(RETURN_AREA + 8, n.hi); return RETURN_AREA;
}
// op 0 add, 1 subtract, 2 multiply, 3 divide, 4 remainder, 5 left shift, 6 right shift.
export function calculate(op: u32, aLo: u64, aHi: u64, bLo: u64, bHi: u64): usize {
  let a = new u128(aLo,aHi), b = new u128(bLo,bHi);
  if(op == 0) return result(a+b);
  if(op == 1) return result(a-b);
  if(op == 2) return result(a*b);
  if(op == 3) return result(a/b);
  if(op == 4) return result(a%b);
  if(op == 5) return result(a << <i32>bLo);
  if(op == 6) return result(a >> <i32>bLo);
  unreachable(); return 0;
}
export function checked(op: u32, aLo: u64, aHi: u64, bLo: u64, bHi: u64): usize {
  let a = new u128Safe(aLo,aHi), b = new u128Safe(bLo,bHi);
  if(op == 0) return result(a+b);
  if(op == 1) return result(a-b);
  if(op == 2) return result(a*b);
  unreachable(); return 0;
}
export function parse(ptr: usize, len: usize): usize {
  let text=String.UTF8.decodeUnsafe(ptr,len);
  let value=u128.fromString(text);
  if(ptr) heap.free(ptr);
  return result(value);
}

export function decimal(lo: u64, hi: u64): usize {
  let text=new u128(lo,hi).toString();
  let bytes=String.UTF8.byteLength(text), ptr=heap.alloc(bytes);
  String.UTF8.encodeUnsafe(changetype<usize>(text),text.length,ptr);
  store<usize>(RETURN_AREA,ptr);store<usize>(RETURN_AREA+4,bytes);return RETURN_AREA;
}
export function cabi_realloc(oldPtr: usize, oldSize: usize, align: usize, newSize: usize): usize {
  if(newSize == 0) { if(oldPtr) heap.free(oldPtr); return 0; }
  let ptr=heap.alloc(newSize);
  if(oldPtr) { memory.copy(ptr,oldPtr,min(oldSize,newSize)); heap.free(oldPtr); }
  return ptr;
}
export function cabi_post_decimal(ptr: usize): void { heap.free(load<usize>(ptr)); }
