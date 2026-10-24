# SQLite

SQLite 3.54.0, packaged from pinned upstream sources with the
Wasm-hosted C toolchain. SQL query component and npm/Rust packages.

## Supported interface

The interface described here has passed its package runtime checks.

- Fresh in-memory database per call; no persistence, extensions, WAL, or threading.

The WIT contract and wrapper sources in this directory define the exported API.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build sqlite --out out/sqlite-run
python3 build.py verify sqlite --out out/sqlite-run
python3 build.py package sqlite --out out/sqlite-run --dist dist/sqlite-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.
