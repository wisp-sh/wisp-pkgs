# CPDF for WASI

This Wisp packaging integration is pre-alpha. CPDF retains its upstream 2.9.2
version; the Wisp command package format and publication interface may change.

CPDF and CamlPDF 2.9.2, built from pinned upstream sources with the OCaml 4.14.2
toolchain in `../../wisp-buildtools/ocaml`. OCaml compilation, C stub compilation,
linking and Component assembly run inside Wasm. The resulting command includes
its bytecode and runtime. It needs no OCaml installation or separate libraries.

## Run

Use Wasmtime 49 with WebAssembly exception support. The standard Wasmtime
distribution configured by `WISP_BOOTSTRAP_WASMTIME` works. The current Wisp worker also enables exceptions. Older minimal hosts must be
rebuilt before running this package.

```sh
source ../../wisp-buildtools/env.sh
"$WISP_BOOTSTRAP_WASMTIME" run -W exceptions=y \
  --dir "$PWD/data::/data" dist/cpdf.component.wasm \
  -create-pdf -create-pdf-pages 3 -o /data/blank.pdf

"$WISP_BOOTSTRAP_WASMTIME" run -W exceptions=y \
  --dir "$PWD/data::/data" dist/cpdf.component.wasm -pages /data/blank.pdf
# 3
```

Create the host `data` directory first. Both `dist/cpdf.wasm`, a WASI Preview 1
core command, and `dist/cpdf.component.wasm`, a WASI command Component, accept
the upstream CLI arguments. Filesystem access is limited to the directories
you grant. Run `-help` for the command reference.

`python3 run.py -help` is a convenience launcher that grants access to the
current directory. It also accepts `--dir HOST::GUEST` for additional mounts.

## Build and verify

```sh
source ../../wisp-buildtools/env.sh
python3 fetch.py
python3 build.py --wisp ../../wisp/target/debug/wisp
python3 verify.py
python3 package.py
```

`fetch.py` checks archive and adapter hashes in `source.lock.json`. Existing
Git checkouts must be at the locked revisions. Source compilation is offline.
`--work-dir` selects build storage. `--resume` reuses compiled OCaml modules
only when source and compiler inventories match. `--ocaml-toolchain` selects
an installed OCaml package; shared LLVM and Clang headers can be selected with
`WISP_LLVM_TOOLCHAIN`, `WISP_LLVM` and `WISP_CLANG_RESOURCE_DIR`.

`verify.py --rebuild` recompiles while native compiler executables are blocked
on PATH. It tests page creation and counting, extraction, merging, rotation,
metadata, text stamping, compressed streams, AES256 encryption/decryption,
invalid input rejection and command Component execution. Evidence is recorded
in `dist/build.json` and `dist/verification.json`.

The build emits reusable `cpdf.cma` and `camlpdf.cma` libraries, interfaces and
Wasm C stubs in `dist/ocaml/`. These target this toolchain's 32 bit runtime.
`dist/wisp.toml` and `dist/wit/` describe the prebuilt command Component.
With `--wisp`, the build also produces Wisp's Component build output in
`dist/release/`, including its contract and build receipt.

Wisp validates the Component and its contract. Executing it still requires a host
with exception support. No public registry publication is part of this recipe.

## Limits and sources

The CLI uses WASI clocks and filesystem APIs. The local `Unix` port implements
the two functions used by this release, `time` and `localtime`, with UTC dates.
Subprocesses are unavailable, so operations that invoke Ghostscript, external
image converters or other external executables cannot run. The rest of the CLI
is compiled; the operations listed in the verification report have been tested.

CPDF is AGPL-3.0-or-later. CamlPDF is LGPL-2.1-or-later with its upstream linking
exception. The distribution includes source archives, build recipes and license
notices, including the OCaml runtime and WASI dependencies. Upstream C and OCaml
files retain their individual notices.

Source repositories are [cpdf-source](https://github.com/johnwhitington/cpdf-source)
and [camlpdf](https://github.com/johnwhitington/camlpdf). The matching `v2.9.2`
commits and source archive hashes are recorded in `source.lock.json`.
