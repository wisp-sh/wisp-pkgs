# kotlinx.collections.immutable

This recipe builds version 0.3.8 from the pinned official source archive. All common and JVM source files compile together with the installed Kotlin 2.4.21 compiler inside the Wasmtime-hosted shared JVM. Explicit common-source and multiplatform flags select upstream's JVM implementation without Gradle. A retained compatibility patch aliases two map builders' base class to `PortableMutableMap`, which supplies only default `MutableMap` operations. Their upstream trie storage, mutation and snapshot algorithms are unchanged. TeaVM runs in the same guest JVM; generated C compiles and links through the Wasmtime LLVM provider. No precompiled Maven collections library or native application compiler is used. The failed compatibility attempts and exact source adaptation remain in `evidence/`.

```sh
python3 packages/kotlinx-collections-immutable/build.py --out out/round2/kotlinx-collections-immutable
python3 packages/kotlinx-collections-immutable/build.py --out out/round2/kotlinx-collections-immutable --offline
```

The offline build needs the pinned archive in `.cache/round2/kotlinx-collections-immutable`. Work directories remain there. Every compiler stage takes `.cache/compiler-memory.lock`, uses `.cache/tmp` as `TMPDIR`, and records resource availability before it starts. Receipts contain per-source hashes, installed compiler manifest hashes and exact guest commands. Native compiler guards, logs and the atomic report remain available on failure. Existing compiler distributions are bootstrap prerequisites; the recipe does not rebuild them.

The scalar WIT API supports persistent lists and hash maps of signed 32-bit integers. Every mutation returns a new handle. Earlier handles retain their snapshots. List and map handles have separate namespaces. `reset()` invalidates both namespaces; each admits 4,096 snapshots before returning `-1`. Use separate instances for independent callers.

```js
import * as c from './out/round2/kotlinx-collections-immutable/library/node/index.js';
c.reset();
const empty = c.listnew();
const a = c.listadd(empty, 20);
const b = c.listadd(a, 22);
console.log(c.listsize(empty), c.listsize(b), c.listget(b, 1)); // 0 2 22
const m = c.mapput(c.mapnew(), -7, 42);
console.log(c.maphas(m, -7), c.mapget(m, -7)); // 1 42
```

`listset`, `listget` and `listsize` inspect or update lists. `mapput`, `mapremove`, `mapget`, `maphas` and `mapsize` operate on maps. Mutations return `-1` for invalid handles, indices or capacity exhaustion. Size calls return `-1` for invalid handles. `listget` returns zero for an invalid handle or index; `mapget` returns zero for absent keys or invalid handles. Check size and membership to distinguish zero from absence. This wrapper does not expose generic Kotlin values, ordered maps or sets.

Tests cross the list and hash-trie boundaries using caller-supplied values, preserve old snapshots after writes and removals, and repeat calls on the same instance. `selftest()` also exercises upstream mutable builders and verifies that later builder edits preserve built snapshots. It returns one after its assertions pass. The guest JVM runs the same compiled upstream code before Component compilation.

The upstream Apache 2.0 license, Kotlin compiler and standard library notices, guest JVM notices, TeaVM runtime notices, WASI SDK notices and Preview 1 adapter notice are retained under `licenses/` and checked byte for byte in the generated npm and Rust archives. Source pins are in `source.json`; the receipts identify the existing compiler bootstrap distributions by manifest hash. A source compile alone does not produce a passed report. Component packaging and runtime API tests must pass too.

Wisp packaging uses native Cargo only for `package --offline --no-verify`, native npm only for `pack --ignore-scripts`, and native Node for binding generation and runtime tests. Recipe guards admit those exact archive commands and Rust version metadata, record them in `native-packaging.log`, and reject native source compilation. Packaging and JavaScript library loading also take the shared compiler lock.

The output retains each original notice file. For Wisp's 16-file metadata limit, deterministic notice bundles concatenate those exact bytes with source labels. `notice-index.json` records byte offsets and hashes. Archive checks recover every original notice from both npm and Rust archives and compare its bytes.

The all-source compile exposed a Bovine `major_gc` memory fault with its default 512 MiB heap. The recipe derives a bounded 768 MiB guest from the pinned JVM. The helper locates the launcher's `main` function and changes one same-length heap-size instruction, checks that all other bytes match, and records both hashes and the exact offset. The installed JVM and collector stay unchanged. This avoids a native bootstrap; it does not claim to repair the collector. The source-equivalent configuration patch and derivation helper are retained in `evidence/`.

The recipe automatically supplies JCO's documented `--bindgen-enable-wasm-exnref` option using the retained `jco-exnref.mjs` Node preloader. It applies only to the authenticated JCO transpile invocation, identically during pack and validation. Generated Node bindings were tested with Node 24.20.0 and Wasm exception-reference support.
