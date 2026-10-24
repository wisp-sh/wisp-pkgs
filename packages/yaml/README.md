# yaml

yaml 2.8.1, packaged from pinned upstream sources with the
Wasm-hosted TypeScript toolchain. Caller-supplied YAML/JSON conversion and multi-document streams.

## Supported interface

The interface described here has passed its package runtime checks.

- JSON-compatible data subset, bounded alias expansion, no filesystem, network or async API.

The WIT contract and wrapper sources in this directory define the exported API.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build yaml --out out/yaml-run
python3 build.py verify yaml --out out/yaml-run
python3 build.py package yaml --out out/yaml-run --dist dist/yaml-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.
