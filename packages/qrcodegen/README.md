# QR Code generator

QR Code generator 1.8.0, packaged from pinned upstream sources with the
Wasm-hosted C toolchain. QR SVG Component and npm/Rust package recipe.

## Supported interface

A successful build and package admission have not yet been verified.

- No successful build or admission recorded after command-host failures.

The WIT contract and wrapper sources in this directory define the exported API.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build qrcodegen --out out/qrcodegen-run
python3 build.py verify qrcodegen --out out/qrcodegen-run
python3 build.py package qrcodegen --out out/qrcodegen-run --dist dist/qrcodegen-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.

## API details

The API is `generate-svg(text, level, quiet-zone) -> result<string, string>`.
ECC levels are `low`, `medium`, `quartile`, and `high`. The encoder chooses
the smallest version and mask automatically, without boosting the selected ECC.
The quiet zone is 0..32 modules; use at least 4 for scanning. The SVG has a white
background and black modules. Input text is encoded into the QR matrix and is
never inserted as XML. Embedded NUL is rejected. Empty text is valid.

Capacity depends on encoding and ECC. The maximum is 7,089 numeric digits at
low ECC. Arbitrary UTF-8 text has a smaller byte limit. There is no binary-data
API, ECI selection, explicit mask, or explicit version control in this wrapper.

After installing the generated `library/node.tgz`, a Node consumer can use:

```javascript
import { generateSvg } from '@wisp/qrcodegen';
const svg = generateSvg('https://example.org', 'medium', 4);
```

The build checks matrices against the Python implementation from the same
upstream release, including UTF-8, all ECC levels, capacity boundaries, quiet
zones, errors, and repeated calls. Matching matrices do not establish that every
scanner application can read every rendering.

See [the combined consumer example](../../examples/showcase/README.md) for local
npm/Rust archive installation and QR SVG compression.
