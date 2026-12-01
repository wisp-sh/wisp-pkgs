# Arti

Arti 0.47.0, built from pinned upstream sources with the Wasm-hosted Rust
toolchain targeting WASI Preview 3. This recipe tracks the tor-socksproto
executable and upstream Rust library compatibility milestone.

## Supported interface

The SOCKS protocol milestone works. Full-client compilation and Tor networking
remain incomplete, so this recipe does not provide a working Tor client.

- Full Tor client is incomplete.
- Full-client compilation received SIGKILL under memory pressure.
- The selected libc build script separately reproduces unsupported WASI subprocess execution when querying rustc --version.
- Tor bootstrap and connectivity remain unverified; networking needs further porting assessment.

The WIT contract and wrapper sources in this directory define the exported API.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build arti --out out/arti-run
python3 build.py verify arti --out out/arti-run
python3 build.py package arti --out out/arti-run --dist dist/arti-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.
