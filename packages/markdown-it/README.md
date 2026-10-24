# markdown-it

markdown-it 15.0.3, packaged from pinned upstream sources with the
Wasm-hosted JavaScript toolchain. Markdown component and npm/Rust packages.

## Supported interface

The interface described here has passed its package runtime checks.

- Compiler initialization is deferred until the first export call; verified in Node without JSPI.

The WIT contract and wrapper sources in this directory define the exported API.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build markdown-it --out out/markdown-it-run
python3 build.py verify markdown-it --out out/markdown-it-run
python3 build.py package markdown-it --out out/markdown-it-run --dist dist/markdown-it-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.
