# pugixml

pugixml 1.16, packaged from pinned upstream sources with the
Wasm-hosted C++ toolchain. XML/XPath component and npm/Rust packages.

## Supported interface

The interface described here has passed its package runtime checks.

- Built without C++ exceptions or STL; XPath remains enabled.

The WIT contract and wrapper sources in this directory define the exported API.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build pugixml --out out/pugixml-run
python3 build.py verify pugixml --out out/pugixml-run
python3 build.py package pugixml --out out/pugixml-run --dist dist/pugixml-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.
