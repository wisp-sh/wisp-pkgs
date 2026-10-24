# YAML 2.8.1

This package compiles the official eemeli/yaml v2.8.1 TypeScript release source with esbuild in Wasmtime, then compiles and links its QuickJS Component with the Wasmtime-hosted JavaScript adapter. It does not compile published JavaScript or run Node during application compilation. The source imports use the same process and Buffer substitutions as upstream config/rollup.browser-config.mjs; browser-target.patch records the exact source changes. Binary tags requiring atob/btoa are outside the JSON API scope.

`parse-yaml(text)` parses caller-supplied YAML into JSON. `parse-documents(text)` returns an array for YAML streams. `stringify-json(json)` serializes caller-supplied JSON into YAML. Each function returns a JSON envelope with `ok` and either `value` or `error`. Aliases allow up to 100 expansions. Upstream errors remain errors. JSON excludes custom tags, cyclic object graphs, and non-JSON JavaScript values. No filesystem, network, Node builtins, or async API is exposed.

Build with `python3 packages/yaml/build.py --out out/round2/yaml`. Add `--offline` after the pinned archive is cached. The recipe takes the shared compiler memory lock for compiler and packaging processes. Source preparation is Python file I/O only. `component.wasm.build.json` records hashes of every parsed upstream TypeScript input and compiler stage. The adapter's prebuilt compiler/runtime bootstrap is documented in vise-buildtools/javascript/README.md. Runtime initialization is lazy and guarded, inherited from the existing markdown-it fix.

Invoke with `wasmtime run --invoke 'parse-yaml("name: 世界")' out/round2/yaml/component.wasm`. The output directory also contains validated Wisp npm and Rust archives. Native Node is used only to consume the generated npm package after compilation. The consumer tests caller text, aliases, multi-document streams, malformed input, Unicode, and repeated calls in one instance.

`notices/` retains upstream ISC and linked QuickJS, Rust, componentize-qjs, and adapter license notices. Their combined text is embedded in npm and Rust archives. No public publishing occurs.
