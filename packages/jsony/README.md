# jsony 1.1.6

This is treeform/jsony's upstream typed JSON parser and serializer, compiled by
Nim 2.2.12 inside Wasmtime. Callers can send their own UTF-8 JSON through two WIT
functions:

* `roundtrip(input: string) -> string` parses with jsony into std/json JsonNode
  and serializes with jsony.
* `typed-roundtrip(input: string) -> string` parses with jsony into a Nim object
  with `name: string`, `values: seq[int32]`, and `enabled: bool`, then serializes
  that object. Missing fields receive Nim defaults. Unknown fields follow
  jsony's upstream skip behavior.

Failures return JSON with an `error` string from the upstream parser. This API
preserves jsony's parsing policy; it is not a strict JSON compliance validator.
Numbers outside the chosen types retain upstream conversion behavior. Inputs
are limited to 1 MiB. The component is synchronous. Strings and result buffers
remain live until lifting completes; the next call frees earlier lowered input
allocations, and Nim manages parsed values and results through ORC. A separate
allocator keeps the WASI adapter's persistent pages outside that cleanup.

```sh
python3 packages/jsony/build.py --out out/round2/jsony
python3 packages/jsony/build.py --out out/round2/jsony --offline
```

source.json pins the official 1.1.6 source archive and checksum. The recipe uses
local imports from its src directory and bypasses Nimble. The real Nim frontend
emits C, then the installed WASIp3 Clang/LLVM/LLD backend compiles each generated
unit and links the reactor. All application compilation and linking run inside
Wasmtime under the shared compiler-memory.lock. The installed prebuilt WASI
runtime is linked; no compiler bootstrap runs here. The Nim toolchain's native
bootstrap procedure is documented in /home/luap/vise-buildtools/nim/README.md.
compiler.patch records low memory runner JIT settings and explicit standard
library search paths for legacy imports such as upstream's `import macros`. TMPDIR is .cache/tmp.

Outputs include component.wasm, core.wasm, WIT, manifest, generated C units,
backend command JSON, source and compiler receipts, logs, notices, and validated
npm and Rust archives. JavaScript exports are `roundtrip` and `typedRoundtrip`:

```js
const value = JSON.parse(typedRoundtrip('{"name":"世界","values":[20,22],"enabled":true}'));
```

smoke.mjs tests supplied objects and text, typed defaults and unknown fields,
nested values, Unicode and surrogate pairs, escaping, invalid JSON and typed
errors, and 600 repeated success/error calls in one component instance.
report.json is atomic on both success and failure. `--reuse-component` verifies
the component receipt, source inputs, and runner before testing it again.

The MIT jsony and Nim licenses, linked WASI libc notices, LLVM compilation
notices, and Wasmtime adapter notice are retained under licenses and in both
library archives. No native compiler is allowed during the application build.

Wisp packages Rust with native `cargo package --offline --no-verify` and npm
with `npm pack --json --ignore-scripts`. Restricted proxies permit only those
archive operations and Rust version metadata, with npm offline and scripts
disabled. host-packaging.log records them. Application compilation remains
Wasm hosted. The original notices are also retained individually in
license-inputs. One readable notice bundle, with names, SHA-256 hashes and byte
lengths, carries every original notice into both standalone library archives.
