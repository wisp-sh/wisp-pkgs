# QR Code generator

Nayuki QR-Code-generator v1.8.0, compiled from pinned C sources by the
Wasmtime-hosted Clang compiler. The recipe creates a Component, npm archive,
and Rust crate through Wisp. `source.json` records the archive and SHA-256.
Complete upstream MIT notices and linked runtime notices accompany the outputs.

The recipe is implemented. A successful build and admission have not yet been
confirmed because the command host stalled. Check the actual `report.json`
before treating any output as a verified package.

```sh
python3 build.py build qrcodegen --out out/qr-run
python3 build.py verify qrcodegen --out out/qr-run
python3 build.py package qrcodegen --out out/qr-run --dist dist/qr-run
```

The downloaded source is cached under `packages/qrcodegen/.cache`. A later
build can use `--offline`. Set `WISP_BUILDTOOLS_ROOT` and `WISP_ROOT` to select
other tool checkouts. The defaults are `../wisp-buildtools` and `../wisp`.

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
