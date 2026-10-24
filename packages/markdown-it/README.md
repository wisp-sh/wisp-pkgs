# markdown-it

Packages upstream markdown-it 15.0.3 as a synchronous WebAssembly Component.
The API exports `render(string) -> string` and `render-inline(string) -> string`.
Raw HTML is escaped and linkification is enabled.

```sh
python3 packages/markdown-it/build.py --out out/markdown-it
python3 packages/markdown-it/build.py --out out/markdown-it-offline --offline
```

The lock pins every npm archive by SHA-512. Python fetches and extracts the
archives without npm or lifecycle scripts. Dependencies are cached in `.cache/npm`.
The Wasm esbuild and componentizer guests in `vise-buildtools/javascript`
compile and assemble the component under Wasmtime. Node and native compilers
are blocked during compilation and smoke tests. TypeScript type checking is
outside the compiler adapter's contract.

Smoke cases cover headings, inline markup, Unicode, HTML escaping, linkification,
and tables. Reports include commands, logs, exact expected output, compiler
receipts, and artifact SHA-256 hashes. The Wisp project contains upstream
license notices for all runtime packages.

The output also includes validated npm and Rust library packages. Their Node
consumer test checks Unicode, escaping, and 100 repeated calls. Standalone
archives retain the npm dependency notices, QuickJS/runtime notices, and the
Wasmtime adapter license. Runtime notices are checked in with file hashes and
source archive records; the upstream runtime SBOM accompanies them.
Identical license texts are included once in `THIRD-PARTY-NOTICES.txt`, with all
original filenames listed above each text. The separate originals remain in
the component bundle. This fits Wisp's notice-file count limit while retaining
the complete texts in each standalone archive.

Set `WISP_BUILDTOOLS_ROOT`, `WISP_ROOT`, or explicit tool environment variables
to use checkouts outside the default `~/vise-buildtools` and `~/vise` locations.
Use a fresh output directory for each build.

The initial installed esbuild guest lacked the input digests required by the
current adapter, and the componentizer still used the old `vise-validate` export.
Both guests were rebuilt from the existing pinned toolchain sources. Their
verified inventory update is retained in `patches/javascript-guest-inventory.patch`.
The componentizer also needed a compatibility fix for Node package startup.
`patches/javascript-deferred-initialization.patch` defers the wit-dylib
constructor and QuickJS initialization until the first exported call, once per
instance. Compilation still initializes and validates the source through a
private validator export. The generated Node package needs no JSPI flag.
Evidence under `evidence/` records the source and compiler hashes, six Wasmtime
cases, the Node consumer, and all 19 compiler regression checks.
To reproduce the compiler bootstrap before an application build:

```sh
python3 packages/markdown-it/prepare-toolchain.py --offline
```

This separate bootstrap requires native Rust 1.99.0, its WASIp1 target, and Go
1.27.2. It checks source hashes, builds both compiler guests, validates their
Wasm, and installs them only if they match the recorded compiler artifacts.
The normal package build does not invoke these native compilers.
