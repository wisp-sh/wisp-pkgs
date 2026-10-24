# Build and package recovered recipes

> Pre-alpha. This guide describes local builds. Historical `out/` and `dist/`
> directories are not committed. See [recorded support](recovered-packages.md)
> and the saved [reports](../reports/) for the imported results.

Real projects built with the Wasmtime-hosted compilers in `wisp-buildtools`.
The initial packages are Arti, SQLite, pugixml, gojq, and markdown-it. Each recipe
pins upstream archives, retains notices, executes smoke tests, and records
commands and artifact hashes. Application compilation uses the Wasm compilers.
Native tools may bootstrap compiler guests or generate distribution bindings.

The next batch covers Zig's zig-clap, Nim's jsony, AssemblyScript's as-bignum,
Swift Collections, Java's jsoup, Kotlin's immutable collections, Python-Markdown,
Grain-Toml, and TypeScript's yaml. Use the individual reports to distinguish a
verified package from a compatibility milestone with unresolved failures.

The original additional-language outputs were under `out/round2`; their historical index
is `dist/round2/index.json`. Swift Collections now passes
after a streaming split reduced compiler loading memory. Its current output is
under `out/swift-small-final`, with a component and validated npm/Rust archives.
The original blocked build bundle remains available as failure evidence.
[results.json](../results.json) records the latest accepted output for each project.
Fourteen packages pass; full Arti remains blocked beyond its SOCKS milestone.

[Zstandard](../packages/zstd/README.md) adds binary compression and decompression.
Its Component, admitted npm/Rust archives, installed npm runtime checks and
native zstd frame exchange pass. Its native Rust consumer build timed out, so
the overall result stays blocked. The
`dist/zstd-20261023-final/zstd-1.5.7-compatibility.zip`
preserves the working outputs and failure evidence, with 121 artifact hashes
checked in `dist/zstd-20261023-final/index.json`.

The additional [qrcodegen](../packages/qrcodegen/README.md) recipe and
[combined Node/Rust example](../examples/showcase/README.md) remain unverified
after the earlier command-host failures.

Other candidates worth packaging are
[utf8proc](https://github.com/JuliaStrings/utf8proc) for Unicode normalization,
[stb_image](https://github.com/nothings/stb/blob/master/stb_image.h) for image
decoding, [PCRE2](https://github.com/PCRE2Project/pcre2) for regex matching, and
[Expr](https://github.com/expr-lang/expr) for Go expression evaluation.
These are proposed additions, without verified recipes in this repository.

```sh
python3 build.py list
python3 build.py build all --out out/run-01
python3 build.py verify all --out out/run-01
python3 build.py package all --out out/run-01 --dist dist/run-01
```

Use a fresh output directory for each build. To rebuild without downloading
upstream sources, add `--offline` after a successful fetch. Each package's README
describes its cache and any compiler compatibility patches. The recipes can also
run directly, for example `python3 packages/gojq/build.py --out out/gojq`.

The shared runner defaults to `../wisp-buildtools` and `../wisp`. Set
`WISP_BUILDTOOLS_ROOT` and `WISP_ROOT` to select other checkouts. Explicit tool
variables such as `WISP_WASMTIME`, `WISP_RUST`, `WISP_GO_TOOLCHAIN`, `WISP_CLANG`,
and `WISP_CLI` take precedence. Provision compiler packages before application
builds. The markdown-it recipe includes a separate compiler bootstrap helper
for refreshing stale JS toolchain guests.

Packaging freezes the selected Wisp executable under `.cache/tooling` so a
concurrent CLI rebuild cannot change generation or admission partway through a
release. `patches/wisp-compiler-cache.patch` enables Wasmtime code caching and
disables expensive JIT optimization for compiler guests, including Go. This
reduces repeated startup work and memory use without changing the compiler
source or application target.

`build` fetches sources, compiles, and executes the package's smoke tests.
`verify` checks the saved successful test report and all listed artifact hashes;
it does not re-execute the runtime tests. `package` repeats those checks and
creates a ZIP plus a SHA-256 sidecar. Archives include the built artifacts,
notices, original report, and source recipe under `recipe/packages/NAME`.
Caches and extracted working trees are excluded. A blocked package returns a
nonzero exit code and cannot be bundled as a successful package.
When a package already includes a standalone offline recipe, it is preserved;
`bundle.json` identifies the separate shared recipe directory.

The ZIP is a local distribution bundle. Where a recipe produces Wisp library
packages, its artifacts also include the component, npm tarball, Rust crate,
and validated library release metadata. Nothing is published to a registry.

The original workspace linked its accepted local outputs under `out/verified`.
That output directory is not included in this repository. After building the
four library packages into a fresh `out/verified`, check and bundle them with:

```sh
python3 build.py verify sqlite pugixml gojq markdown-it --out out/verified
python3 build.py package sqlite pugixml gojq markdown-it --out out/verified --dist dist/final
```

Build the additional language projects in a fresh directory with:

```sh
python3 build.py build zig-clap jsony as-bignum swift-collections jsoup kotlinx-collections-immutable python-markdown grain-toml yaml --out out/new-languages
```

Compiler runs share `.cache/compiler-memory.lock` to limit peak memory use.
Prepare sources in parallel, then acquire this lock for heavy compiler stages.
Keep scratch files under `.cache/tmp` and retain the report when a stage fails.

Arti's protocol milestone and full Tor client have separate results. Running
`tor-socksproto` successfully does not mark Arti complete. The full client must
bootstrap Tor and establish a connection before its overall report can pass.
An explicitly labeled compatibility bundle can retain a successful runtime
milestone alongside the unresolved full-project failures:

```sh
python3 build.py package-compatibility arti --out build --dist dist
```

Its filename ends in `-compatibility.zip`. Its original report stays blocked,
and `bundle.json` records `packageComplete: false`. The ordinary `package`
command continues to reject blocked reports.

If compilation stops before any upstream runtime milestone, preserve sources,
patches, and failure evidence with `package-attempt NAME`. Its filename ends in
`-blocked.zip` and its kind is `blocked-build-attempt`. It records
`packageComplete: false` and does not claim that a working Wasm binary exists.

Package details live in [Arti](../packages/arti/README.md),
[SQLite](../packages/sqlite/README.md), [pugixml](../packages/pugixml/README.md),
[gojq](../packages/gojq/README.md), and [markdown-it](../packages/markdown-it/README.md).
Compiler fixes outside this repository are retained as patches beside the
recipes or in `patches/`. Preserve existing local changes before applying them.

[ts-rust](../packages/ts-rust/README.md) uses the upstream core Wasm filesystem
ABI. Its recipe packages the original Node/browser API, a Python Wasmtime host,
a WASI CLI and compressed Rust target libraries. These artifacts use a core
module rather than Wisp's generated Component library packages. Its report
records runtime validation separately from the protected upstream acceptance
suites and browser testing.

Run the packaging integrity checks with:

```sh
python3 -m unittest discover -s tests -v
```

Check the actual ZIP contents, checksum sidecars, and embedded report hashes,
then write an index with:

```sh
python3 verify_dist.py dist/final/*.zip --index dist/final/index.json
```
