# Wisp packages pre-alpha

> Pre-alpha. APIs, package formats and supported interfaces may change.

Source repository: [wisp-sh/wisp-pkgs](https://github.com/wisp-sh/wisp-pkgs).

This repository contains [CPDF](cpdf/README.md) and 17 recovered package recipes.
The [package support record](docs/recovered-packages.md) documents each recipe's
language, tested interface, limitations and saved result. Fourteen recovered
packages have recorded passing results. Arti and Zstandard remain incomplete;
qrcodegen and the combined consumer example remain unverified.

## Build and verify

[CPDF](cpdf/README.md) packages Coherent PDF Command Line Tools and CamlPDF 2.9.2
with the Wasm hosted OCaml compiler. The other recipes use the shared runner:

```sh
python3 build.py list
python3 build.py build sqlite --out out/run-01
python3 build.py verify sqlite --out out/run-01
python3 build.py package sqlite --out out/run-01 --dist dist/run-01
python3 -m unittest discover -s tests -v
```

See [the build guide](docs/recipes.md) for compiler provisioning, tool overrides,
offline builds and incomplete compatibility bundles. Generated archives, source
caches and build outputs are excluded from Git. The saved [results](results.json)
and [reports](reports/) retain the historical evidence; importing a recipe does
not count as a fresh build. All recipes are pre-alpha, including those with
passing results.

## CI publication

Pushes and pull requests check both CPDF and the recovered recipes without
publication credentials. The [CI publication workflows](docs/publishing.md)
build and upload verified packages to Wisp server on matching `PACKAGE-vVERSION` releases. CPDF retains its
command/source archives; recovered recipes publish verified ZIP bundles with
their components, generated packages, reports and notices. Pushes and PRs build
affected recipes. Manual dispatch can build one recipe or all 17.

The [language support matrix](https://github.com/wisp-sh/wisp-buildtools/blob/main/docs/language-support.md)
describes compiler support. Per-package restrictions are documented here.

## License

Wisp-authored code in this repository uses Apache-2.0. Upstream sources, compiler
payloads and packaged applications retain their own licenses and notices.
