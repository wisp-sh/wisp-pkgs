# Kotlin immutable collections

Kotlin immutable collections 0.3.8, packaged from pinned upstream sources with the
Wasm-hosted Kotlin toolchain. Persistent signed-integer lists and hash maps.

## Supported interface

The interface described here has passed its package runtime checks.

- Scalar handle API; bounded snapshot count and explicit reset; Kotlin generic object bindings are outside scope.

The WIT contract and wrapper sources in this directory define the exported API.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build kotlinx-collections-immutable --out out/kotlinx-collections-immutable-run
python3 build.py verify kotlinx-collections-immutable --out out/kotlinx-collections-immutable-run
python3 build.py package kotlinx-collections-immutable --out out/kotlinx-collections-immutable-run --dist dist/kotlinx-collections-immutable-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.
