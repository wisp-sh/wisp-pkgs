# gojq 0.12.17

This package builds the upstream jq interpreter as a WASIp1 command and a reusable Component. Go 1.27.2's compiler and linker both run in Wasmtime. The build never invokes a native Go compiler.

```sh
python3 packages/gojq/build.py --out out/gojq
python3 packages/gojq/build.py --out out/gojq-offline --offline
```

The first run downloads the seven exact module archives in `source.json`, verifies their SHA-256 hashes, and caches them in `.downloads`. `--offline` uses those cached archives and performs no downloads. The library needs gojq and timefmt-go. The CLI also includes upstream YAML, terminal, and Unicode width dependencies. All upstream license files, patent notices, the Go runtime and Wasmtime adapter licenses, and gojq's original `go.sum` accompany the output.

The default tools come from `~/vise-buildtools` and `~/vise`. Set `WISP_BUILDTOOLS_ROOT` and `WISP_ROOT` or `VISE_ROOT` for other locations. `WISP_GO_TOOLCHAIN`, `WISP_WASMTIME`, `WISP_CLI`, `WISP_NODE`, `WISP_JCO`, `WISP_WASM_TOOLS`, and `WISP_PREVIEW1_ADAPTER` can override individual tools. `WISP_PKGS_CACHE` overrides the source archive cache. The Wisp CLI must accept the Go 1.27.2 toolchain; the repository's root `patches/wisp-go-1.27.2.patch` records that compatibility fix.

Outputs include `gojq.wasm`, `library/component.wasm`, the WIT contract, Node and Rust library archives, notices, command logs, and `report.json`. Run the command with `wasmtime run out/gojq/gojq.wasm -c '.items | map(.price) | add'` and provide JSON on stdin.

The Component exports `api.evaluate(query: string, input: string) -> string`. Input must contain exactly one JSON document; trailing whitespace is accepted and additional documents or invalid trailing data return an error. The return value is a JSON envelope, either `{"values":[...]}` for every result emitted by the query or `{"error":"..."}`. The wrapper disables external module loading and optional environment/input callbacks, imposes a two-second query deadline, and limits each response to 10,000 results. It preserves arbitrary-precision integer parsing through gojq, but consumers must use a JSON parser that preserves large integers when reading the envelope. The CLI retains upstream behavior.

The build tests map/reduce, Unicode, regular expressions, time formatting, large integers, invalid queries, and runtime errors. A Component call also runs directly in Wasmtime. The generated Node library tests strings across the canonical ABI, JSON errors, empty/multiple results, and 100 repeated calls. Standalone Node and Rust archives each carry the gojq, timefmt-go, Go runtime, and Wasmtime adapter licenses. The source adapter previously skipped every `vendor` directory; `patches/go-vendored-modules.patch` adds dependency discovery with upstream import paths and a regression test. The recipe applies that patch only if the support is absent and the patch cleanly matches.
