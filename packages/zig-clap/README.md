# zig-clap

zig-clap 0.12.0, packaged from pinned upstream sources with the
Wasm-hosted Zig toolchain. Caller-supplied argument-list parser.

## Supported interface

The interface described here has passed its package runtime checks.

- Fixed command grammar; bounded argument count and input storage.

The WIT contract and wrapper sources in this directory define the exported API.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build zig-clap --out out/zig-clap-run
python3 build.py verify zig-clap --out out/zig-clap-run
python3 build.py package zig-clap --out out/zig-clap-run --dist dist/zig-clap-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.
