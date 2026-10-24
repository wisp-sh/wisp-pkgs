# Wisp packages pre-alpha

> Pre-alpha. APIs, package formats and supported interfaces may change.

Source repository: [wisp-sh/wisp-pkgs](https://github.com/wisp-sh/wisp-pkgs).

[CPDF](cpdf/README.md) packages Coherent PDF Command Line Tools and CamlPDF
2.9.2 using the Wasm hosted OCaml compiler in `../wisp-buildtools/ocaml`.

## License

Wisp-authored code in this repository uses Apache-2.0. Upstream sources, compiler
payloads and packaged applications retain their own licenses and notices.

## CI publication

See [CI setup](docs/publishing.md) for the pinned private Actions and the Wisp
server's OIDC configuration. Publishing a `cpdf-vVERSION` GitHub Release builds,
verifies and publishes the command and corresponding source archives. Pull
requests and pushes run recipe checks without publication credentials.

The [language support matrix](https://github.com/wisp-sh/wisp-buildtools/blob/main/docs/language-support.md)
separates compiler features, Component bindings and command-package support.
