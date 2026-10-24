# ts-rust 0.7.0

This recipe rebuilds pingdotgg/ts-rust release v0.7.0, commit
3644f3244d9a93082c69e6691e8b280a0ccc98d0, with the Wasmtime-hosted Rust 1.99.1
compiler. Rustc runs as a WASIp3 Component; the application target is
wasm32-wasip1. Native Cargo resolves locked metadata only. Application sources,
procedural macros and build scripts execute in Wasm.

The package contains the complete upstream ts_wasm compiler, its original
Node/browser API, a Python Wasmtime filesystem host, a small WASIp1 launcher and
target Rust libraries. The checker, parser and emitter sources are unchanged.
The release tag is 0.7.0, while the upstream Cargo/npm Wasm package version is
7.0.0-dev. The compiler's own version is reported by `tsc.wasm --version`.
Source.json records the exact release archive, Cargo lockfile and all 90 registry
archive checksums. The upstream provenance files are preserved verbatim.

The compiler's two custom `ts_host` imports carry filesystem requests. The
included host provides an in-memory filesystem and no WASI filesystem preopens.
Each request creates a new Wasm instance; only compiled code is reused. The
original npm API uses the same lifecycle. See host-contract.md for the ABI,
binary-file support and runtime limits. This is a core Wasm package. No WIT
Component, generated Wisp library or Rust consumer crate is claimed. The target
rlibs in `rust-libraries.tar.gz` require the matching Rust compiler/sysroot and
their dependency artifacts. Extract them with `tar -xzf rust-libraries.tar.gz`.

Build and verify from the wisp-pkgs root after installing the compiler SDK and
applying the bundled runner compatibility patch if its base hash matches:

```sh
python3 packages/ts-rust/build.py --out out/ts-rust
python3 packages/ts-rust/build.py --offline --out out/ts-rust-offline
python3 build.py verify ts-rust --out out
python3 build.py package ts-rust --out out --dist dist/ts-rust
```

The stable guest build cache resumes only after verifying sources, compiler,
commands, generated files, execution logs and artifact hashes. Use
`--compiler-out PATH` to choose a fresh compiler build cache. All heavy phases
share .cache/compiler-memory.lock. TMPDIR is .cache/tmp. The driver blocks native
application compilers and runs upstream npm tests without installation scripts.

Direct Wasmtime command, with an explicit project preopen:

```sh
wasmtime run --dir "$PWD/my-project::/workspace" \
  --env TS_RUST_CWD=/workspace out/ts-rust/tsc.wasm -p /workspace
```

Node uses the retained original API:

```js
import { tsc } from './out/ts-rust/npm/node.js';
const result = await tsc(['--strict', '--noEmit', 'input.ts'], {
  cwd: '/project',
  files: { '/project/input.ts': 'const n: number = "wrong";' },
  diagnostics: 'json'
});
console.log(result.exitCode, result.diagnostics);
```

The Wasmtime host accepts the same text-map request through JSON:

```sh
WISP_WASMTIME_PYTHON=/path/to/wasmtime-python-49 \
python3 out/ts-rust/wasmtime_host.py --module out/ts-rust/ts_rust.wasm \
  --request request.json --output response.json
```

Validation includes the 15 original upstream Node tests, 11 additional cases and
12 error/clean/error cycles, plus equivalent Wasmtime requests. The cases check
TypeScript diagnostics, UTF-16 positions after an astral character, bundled DOM
libs, multi-file imports, JavaScript/declaration output, BOMs, filesystem errors,
unsupported modes and isolation. Report.json records which checks actually ran;
a complete package requires every reported test to pass. Protected upstream Go,
Query/Hono, full-corpus and browser acceptance remain unrun.

Compatibility changes are explicit:

* The Rust runner accepts both cdylib link-argument directive spellings and
  applies them only to the selected root cdylib. The upstream module uses this
  to reserve its 32 MiB linear-memory stack.
* The runner removes nested preopens already covered by an existing parent.
  This preserves the existing capabilities and permits workspace-relative
  parent reads used by the upstream library-packing build script.
* num-traits 0.2.19's build script cannot spawn rustc through autocfg in WASI.
  Its sole total_cmp probe is replaced with a pinned feature declaration after
  compiling and executing the real probe with Rust 1.99.1. The feature probe,
  original failure and adapter hashes are retained. No arithmetic code changes.

The complete upstream LICENSE, NOTICE, license tree and provenance files are
copied byte for byte, including the full TypeScript third-party notice and the
separate vscode-languageserver license. Registry dependency and Rust runtime
notices are retained separately and copied into the npm archive. The npm
package's only metadata adaptation adds those notices to its file list.

Jev scanning could not run because TYPESAFE_API_KEY was unset. No clean scan or
full upstream compatibility claim is made. Nothing is published to a registry.
