# gojq

gojq 0.12.17, packaged from pinned upstream sources with the
Wasm-hosted Go toolchain. WASIp1 CLI, query component, and npm/Rust packages.

## Supported interface

The interface described here has passed its package runtime checks.

The WIT contract and wrapper sources in this directory define the exported API.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build gojq --out out/gojq-run
python3 build.py verify gojq --out out/gojq-run
python3 build.py package gojq --out out/gojq-run --dist dist/gojq-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.
