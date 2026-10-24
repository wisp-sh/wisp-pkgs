# as-bignum

as-bignum 0.3.1, packaged from pinned upstream sources with the
Wasm-hosted AssemblyScript toolchain. Caller-supplied u128 arithmetic, checked arithmetic and decimal conversion.

## Supported interface

The interface described here has passed its package runtime checks.

- u128/safe.u128 subset; checked failures trap and require a new instance.

The WIT contract and wrapper sources in this directory define the exported API.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build as-bignum --out out/as-bignum-run
python3 build.py verify as-bignum --out out/as-bignum-run
python3 build.py package as-bignum --out out/as-bignum-run --dist dist/as-bignum-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.
