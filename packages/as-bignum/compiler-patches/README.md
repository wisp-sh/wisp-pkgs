# AssemblyScript compiler evidence

The adapter now sets Wasmtime's Cranelift optimization level to `none` and configures the upstream 32768-byte shadow stack whenever the incremental runtime is selected. The prebuilt AssemblyScript and Binaryen Wasm modules remain unchanged.

Upstream assemblyscript-0.28.20/cli/index.js lines 335-338 sets DEFAULT_STACK_SIZE for incremental GC, and src/index-wasm.ts defines that constant as 32768. The previous adapter called setRuntime without setStackSize. Its generated functions retained managed objects only in Wasm locals, so allocating strings could collect a still-live digits buffer. A fresh instance could convert decimal values correctly while repeated calls trapped at upstream utils.ts's digit assertion. The original failure log, Component, compiler receipt, wrapper and fresh-instance diagnostics are retained here.

runtime.py.before preserves the original host runner. runtime.py.after and runtime.py.patch retain this task's changes. The wrapper also releases the canonical ABI's transferred UTF-8 input buffer after parsing it. entry-memory-ownership.patch records that change. The final npm consumer repeats decimal conversions 100 times and compares 500 full-width arithmetic results against independent BigInt calculations. Both tests use real upstream u128 and safe.u128 code.
