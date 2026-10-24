# as-bignum 0.3.1

This recipe builds upstream MaxGraey/as-bignum 0.3.1 AssemblyScript source in Wasmtime. The installed upstream AssemblyScript compiler and Binaryen backend both execute as Wasm modules. Native Node/npm are bootstrap-only prerequisites for the existing compiler bundle and are blocked during this build. The adapter now configures upstream's required 32 KiB shadow stack for incremental GC. Repeated allocation and conversion tests catch the missing-root bug. No compiler binary rebuild is required.

The public Component accepts arbitrary caller-supplied 128-bit unsigned values as two 64-bit limbs, low then high. `calculate(op, a-lo, a-hi, b-lo, b-hi)` returns a pair of limbs. Operations are 0 addition, 1 subtraction, 2 multiplication, 3 division, 4 remainder, 5 left shift, and 6 right shift. Shifts use the low limb of the second value. Ordinary arithmetic follows upstream wrapping behavior. `checked` supports operations 0 through 2 using upstream safe.u128 and traps on overflow/underflow. Divide by zero and invalid operation codes trap too. A trapping instance should be discarded.

`parse(text)` and `decimal(lo, hi)` expose upstream decimal conversions with UTF-8 canonical bindings. Input parsing follows upstream semantics, including whitespace and overflow behavior; it is not a strict arbitrary precision decimal validator. Signed types, u256, floats, and JavaScript transforms are outside this package's scope. No baked-in fixture selector is exposed.

Build with `python3 packages/as-bignum/build.py --out out/round2/as-bignum`, adding `--offline` once the pinned official npm source archive is cached. Source, compiler and backend hashes are recorded in `compiler-receipt.json`. The generated Component and both npm/Rust library archives are validated. Native Node only runs the generated npm consumer tests. All compilation, linking and packaging processes take the shared advisory memory lock.

For example, `wasmtime run --invoke 'calculate(0, 18446744073709551615, 0, 1, 0)' out/round2/as-bignum/component.wasm` returns `(0, 1)`. Tests cover cross-limb carries/borrows, multiplication, division, shifts, wrapping, checked failures, full-width decimal round trips, and repeated calls in one instance.

Upstream, AssemblyScript, and Binaryen Apache-2.0, and Component tooling license texts are retained in `notices/` and in the standalone npm and Rust archives. Compilation notices are retained even where compiler code is not linked into the output.
