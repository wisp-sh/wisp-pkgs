# Grain-Toml

Grain-Toml 06e991c9378d05b6c9f461a5f41eb73dfba19d5c, packaged from pinned upstream sources with the
Wasm-hosted Grain toolchain. Caller-supplied TOML parsing to JSON.

## Supported interface

The interface described here has passed its package runtime checks.

- Scalar Unicode buffer API; upstream duplicate-key/date-validation limits remain.
- JSON cannot retain every TOML numeric type or non-finite number.

The WIT contract and wrapper sources in this directory define the exported API.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build grain-toml --out out/grain-toml-run
python3 build.py verify grain-toml --out out/grain-toml-run
python3 build.py package grain-toml --out out/grain-toml-run --dist dist/grain-toml-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.
