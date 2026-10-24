# Grain-Toml

This recipe pins upstream commit `06e991c9378d05b6c9f461a5f41eb73dfba19d5c` from the official repository. The upstream parser, a Grain-managed text adapter and a JSON conversion wrapper compile with Grain 0.7.2 inside the Wasmtime-hosted QuickJS guest. Grain's upstream OCaml frontend and Binaryen backend execute there as JavaScript. No native Grain, OCaml, Node or application compiler runs during source compilation or linking. The installed compiler distribution is a bootstrap prerequisite; this recipe does not rebuild it.

```sh
python3 packages/grain-toml/build.py --out out/round2/grain-toml
python3 packages/grain-toml/build.py --out out/round2/grain-toml --offline
```

Offline builds require the pinned source archive in `.cache/round2/grain-toml`. Compilation takes `.cache/compiler-memory.lock`, checks free resources and uses `.cache/tmp` as `TMPDIR`. The existing verified compiler bytecode cache at `/home/luap/vise-buildtools/grain/.cache/verification` avoids allocating another roughly 114 MiB compiler copy. It remains external to the package. Logs, source receipts, native compiler guard logs and the atomic report survive failures.

`ScalarText.gr` bridges scalar WIT calls to Grain heap values. Its global roots keep input and output strings live across calls. It converts validated Unicode scalars to Grain characters and strings through the pinned standard library. The wrapper sends the caller's complete string to upstream `Toml.fromString` and converts the resulting tables and arrays recursively to standard-library JSON values.

```js
import * as toml from './out/round2/grain-toml/library/node/index.js';
toml.reset();
for (const c of "name = 'λ 世界 🌾'\nitems = [1, 2]\n")
  toml.push(c.codePointAt(0));
const count = toml.parse();
const json = Array.from({length: toml.length()}, (_, i) =>
  String.fromCodePoint(toml.codepoint(i))).join('');
console.log(count, JSON.parse(json));
```

`reset()` clears both buffers. `push(code)` appends a valid Unicode scalar and returns zero, or `-1` for invalid input. `parse()` returns the root table's entry count; `-1` means an upstream parser error and `-2` means JSON serialization failed. Read result text with `length()` and `codepoint(index)`. Invalid output indices return `-1`. A parse replaces the previous result. Separate instances are needed for interleaved callers.

JSON loses the distinction between TOML integer and float types, and represents date/time values as strings. Standard JSON cannot represent TOML infinities or NaN, so those report serialization failure. This wrapper does not claim complete TOML conformance. Upstream explicitly lists incomplete duplicate-key and date validation. Tests record duplicate-key and invalid-date observations separately; those are upstream behavior, not compiler defects. Malformed input, nested tables, arrays, Unicode, caller-supplied text and repeated calls are runtime tests.

The small retained patch changes upstream's `from "Set"` import to `from "set"` for the lowercase installed standard library on Linux. `evidence/` records exact patches and compiler compatibility evidence. The source receipt includes the patched parser's hash, wrapper and heap adapter hashes, and compiler manifest hash.

The upstream MIT license, Grain compiler LGPL terms, MIT standard library license, QuickJS and compiler dependency notices, WASI SDK notices and Preview 1 adapter notice remain under `licenses/`. The generated npm and Rust archives retain and verify those same notice bytes. The recipe's report is passed only after the real exported API, Wisp packaging and Node runtime tests succeed.

Wisp packaging uses native Cargo only for `package --offline --no-verify`, native npm only for `pack --ignore-scripts`, and native Node for binding generation and runtime tests. Recipe guards admit those exact archive commands and Rust version metadata, record them in `native-packaging.log`, and reject native source compilation. Packaging and JavaScript library loading also take the shared compiler lock.

The output retains each original notice file. For Wisp's 16-file metadata limit, deterministic notice bundles concatenate those exact bytes with source labels. `notice-index.json` records byte offsets and hashes. Archive checks recover every original notice from both npm and Rust archives and compare its bytes.

The JSON adapter wraps its recursive array callback in an explicit lambda. The direct recursive function reference trapped in Grain 0.7.2; scalar values and nested tables already worked. The retained probes and numeric-array regression distinguish that adapter/toolchain behavior from upstream's TOML validation limits.
