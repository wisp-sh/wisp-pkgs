# JavaScript compiler evidence

The pre-existing componentizer binary remains unchanged at SHA-256 88f4ba5baa801a3b2f6c1f4ed52b23a8253c3801cbb6e3fd3f751976f4d592a9. Its earlier lazy initialization fix belongs to the existing workspace and is preserved.

This task changes only the Python host runners to use Wasmtime 49's `-O opt-level=0`, cached compilation, and disabled parallel compilation. Initial testing of `-C opt-level=0` produced `error: failed to parse -C / --codegen option: unknown option: opt-level`. `wasmtime run -O help` confirmed the correct option family. YAML subsequently compiled successfully, and its recipe retains the successful command log and 76 exact bundle input hashes.

`*.before` preserves the runner bytes at task start. `*.after` is the final low-memory runner source. `*.patch` contains this task's changes only. `used-SHA256-FILENAME` preserves the intermediate source bytes whose hashes appear in the successful YAML compiler receipt. The final runners additionally disable parallel compilation. Neither the Wasm compiler nor the QuickJS runtime was rebuilt.

The upstream YAML browser substitutions are a package source adaptation, recorded separately as browser-target.patch and browser-process.ts/browser-buffer.ts. They match upstream config/rollup.browser-config.mjs and do not change YAML parsing logic.
