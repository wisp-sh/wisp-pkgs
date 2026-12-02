# Arti

Arti 0.47.0, built from pinned upstream sources with the Wasm-hosted Rust
toolchain targeting WASI Preview 3. This recipe tracks the tor-socksproto
executable and upstream Rust library compatibility milestone.

## Supported interface

The SOCKS protocol milestone works. The full client remains experimental until
it bootstraps Tor and opens a connection on WASI Preview 3.

The WASI client requires a private, preopened `HOME` and keeps its state and
directory cache under `HOME/arti-wasip3`. After an abnormal exit, lock marker
files remain in place. Clear a stale marker only after confirming that every
client using that storage has exited.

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
