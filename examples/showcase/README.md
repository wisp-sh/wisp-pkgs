# QR generation and binary compression

This example installs the generated local npm archives and builds a native
Rust consumer from the extracted Cargo archives. Node creates a QR SVG and
compresses it. Rust decompresses that frame, generates the same QR SVG, and
compresses it again. Node checks the Rust frame and compares the SVG bytes.

The example is saved but has not completed validation because the command
host stalled. Its output `report.json` records actual results when run.

Build the packages first, using a fresh output directory:

```sh
python3 build.py build qrcodegen zstd --out out/showcase-build
python3 examples/showcase/run.py \
  --qrcode-release out/showcase-build/qrcodegen/library \
  --zstd-release out/showcase-build/zstd/library \
  --out out/showcase-consumers
```

The example requires the pinned Node/npm installation selected by `WISP_NODE`
and a native Cargo toolchain with cached dependencies. npm installs only the
local tarballs, with install scripts disabled. Cargo builds with `--offline`
and `--locked`. The recipes compile library sources with Wasm-hosted Clang;
native Cargo is used here to test an ordinary Rust consumer.

Open `out/showcase-consumers/example.svg` to see the QR image. The output also
contains both compressed frames, the Rust SVG, lockfiles, command logs, and a
report with artifact hashes. Nothing is published to a registry.

Cargo build artifacts are cached under `.cache/showcase-cargo`. Set
`WISP_SHOWCASE_CARGO_TARGET` to reuse another compatible Cargo target directory,
or `WISP_CONSUMER_CARGO` to select another native Cargo executable.
