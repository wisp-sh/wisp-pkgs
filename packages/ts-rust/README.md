# ts-rust

ts-rust 0.7.0, packaged from pinned upstream sources with the
Wasm-hosted Rust toolchain. Complete upstream ts_wasm compiler, original Node/browser API, Wasmtime filesystem host and Rust target libraries.

## Supported interface

The interface described here has passed its package runtime checks.

- Custom ts_host filesystem imports require the included Wasmtime host or upstream JS API. This is a core Wasm package, with no WIT Component or generated Wisp library claimed.
- Upstream requires a fresh instance for each compiler request; watch, profiling and JSON diagnostics with build mode are unsupported.
- The upstream protected Go/Query/Hono acceptance suites and browser runtimes are not validated by this package.

The upstream Node/browser API and the included Wasmtime host define the
exported compiler interface.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build ts-rust --out out/ts-rust-run
python3 build.py verify ts-rust --out out/ts-rust-run
python3 build.py package ts-rust --out out/ts-rust-run --dist dist/ts-rust-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.

See [the host contract](host-contract.md) for custom filesystem imports, request
isolation, Node/browser integration and the included Wasmtime host.
