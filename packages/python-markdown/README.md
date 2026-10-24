# Python-Markdown

Python-Markdown 3.9.0, packaged from pinned upstream sources with the
Wasm-hosted Python toolchain. Caller-supplied Markdown and eleven bundled extensions.

## Supported interface

The interface described here has passed its package runtime checks.

- JSON request through string WIT; no arbitrary third-party plugins or file API.
- WASI 0.2.9 reactor has no inherited network or filesystem preopens; generated hosts deny TCP, UDP and DNS.

The WIT contract and wrapper sources in this directory define the exported API.

Upstream Markdown preserves raw HTML in rendered output. Sanitize the result
before displaying content from untrusted authors in a web page.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build python-markdown --out out/python-markdown-run
python3 build.py verify python-markdown --out out/python-markdown-run
python3 build.py package python-markdown --out out/python-markdown-run --dist dist/python-markdown-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.
