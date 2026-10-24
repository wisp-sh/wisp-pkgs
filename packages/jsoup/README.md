# jsoup

jsoup 1.17.2, packaged from pinned upstream sources with the
Wasm-hosted Java toolchain. Caller-supplied HTML parsing and CSS text selection.

## Supported interface

The interface described here has passed its package runtime checks.

- Scalar Unicode buffer API; no HTTP fetching, filesystem parsing, XPath or serialization.

The WIT contract and wrapper sources in this directory define the exported API.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build jsoup --out out/jsoup-run
python3 build.py verify jsoup --out out/jsoup-run
python3 build.py package jsoup --out out/jsoup-run --dist dist/jsoup-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.
