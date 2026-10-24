# jsony

jsony 1.1.6, packaged from pinned upstream sources with the
Wasm-hosted Nim toolchain. Generic and typed JSON parsing and serialization.

## Supported interface

The interface described here has passed its package runtime checks.

- Typed schema is name:string, values:list<s32>, enabled:bool; upstream parsing policy applies.

The WIT contract and wrapper sources in this directory define the exported API.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build jsony --out out/jsony-run
python3 build.py verify jsony --out out/jsony-run
python3 build.py package jsony --out out/jsony-run --dist dist/jsony-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.
