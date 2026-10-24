# jsoup

This recipe builds jsoup 1.17.2 from the pinned official source archive. All 80 upstream Java files, JSpecify annotation sources and `Wrapper.java` compile with ECJ inside the shared Wasmtime JVM. TeaVM runs in that JVM and its generated C compiles and links with the Wasmtime LLVM provider. No native application compiler runs. Existing compiler distributions are bootstrap prerequisites; this recipe does not rebuild them.

```sh
python3 packages/jsoup/build.py --out out/round2/jsoup
python3 packages/jsoup/build.py --out out/round2/jsoup --offline
```

Downloads and extracted source stay in `.cache/round2/jsoup`. Offline builds require both checksum-verified source archives already there. Compiler stages take the repository's `.cache/compiler-memory.lock`. `TMPDIR` points at `.cache/tmp`. Native compiler guards record forbidden compiler attempts. Compiler receipts list every input source hash, compiler distribution manifest hashes and exact guest commands. Logs and the atomic `report.json` survive failures.

The library parses caller-supplied HTML strings and selects elements by caller-supplied CSS. It joins each matched element's text with a newline, preserving empty entries: `<p></p><p>x</p>` selected with `p` returns count 2 and text `\nx`; two empty paragraphs return `\n`. Read the separate match count to distinguish no matches from a single match with empty text. HTML repair, entity decoding, Unicode, CSS errors, repeated calls and leading, middle, trailing and all-empty matches are tested against the actual Component and generated Node API.

The WIT uses scalar calls supported by the Java compiler. `reset(0)` clears HTML; `reset(1)` clears CSS. Append each Unicode scalar with `push(slot, codepoint)`. `select()` returns the match count, or `-1` and an error message. Read the result with `length()` and `codepoint(index)`. `push` rejects surrogate code points and out-of-range values. Invalid slots and output indices return `-1`. The output remains valid until another selection or reset. Each instance owns its buffers, so interleaved callers must use separate instances.

```js
import * as html from './out/round2/jsoup/library/node/index.js';
for (const [slot, text] of [[0, '<p>Hello <b>世界</b>'], [1, 'p']]) {
  html.reset(slot);
  for (const c of text) html.push(slot, c.codePointAt(0));
}
const count = html.select();
const result = Array.from({length: html.length()}, (_, i) =>
  String.fromCodePoint(html.codepoint(i))).join('');
```

Networking, filesystem parsing, W3C DOM conversion, XPath and HTML serialization are outside this wrapper's contract. Their upstream sources still compile as part of the source milestone. Java compilation uses the installed full JDK API as data, because the smaller TeaVM compile-time SDK omits those unreachable APIs. TeaVM determines which code reaches the library.

`licenses/` retains the upstream MIT license, JSpecify copyright and Apache terms, compiler notices, linked TeaVM runtime notices, WASI SDK notices and the Preview 1 adapter notice. The npm and Rust archives carry the same notice bytes. jsoup source provenance is in `source.json`; compiler bootstrap provenance remains in `/home/luap/vise-buildtools/{java,jvm,teavm}/toolchain.lock.json` and the receipt hashes identify those installed distributions. No Maven jsoup binary is used as proof of compilation.

See the generated `report.json` for the measured status. A source compile or guest JVM test alone does not mark this package passed. Passing also requires the exported Component API, npm/Rust validation and Node API tests.

Wisp packaging uses native Cargo only for `package --offline --no-verify`, native npm only for `pack --ignore-scripts`, and native Node for binding generation and runtime tests. Recipe guards admit those exact archive commands and Rust version metadata, record them in `native-packaging.log`, and reject native source compilation. Packaging and JavaScript library loading also take the shared compiler lock.

The output retains each original notice file. For Wisp's 16-file metadata limit, deterministic notice bundles concatenate those exact bytes with source labels. `notice-index.json` records byte offsets and hashes. Archive checks recover every original notice from both npm and Rust archives and compare its bytes.

TeaVM's C exception handling emits Wasm EH. JCO 1.33.0 must receive `--bindgen-enable-wasm-exnref` for this Component. `component_smoke.py` tests caller-supplied text through Wasmtime's actual Component API independently of JCO. A missing Wisp generator flag is recorded separately in `integration-notes.json`, rather than weakening Java exception behavior.

The recipe automatically supplies JCO's documented `--bindgen-enable-wasm-exnref` option using the retained `jco-exnref.mjs` Node preloader. It applies only to the authenticated JCO transpile invocation, identically during pack and validation. Generated Node bindings were tested with Node 24.20.0 and Wasm exception-reference support.
