# Swift Collections 1.1.4

Status: passed. The component, npm archive and Rust crate are validated. All
three complete upstream targets compile with Wasmtime-hosted Swift 6.3.3 and its
pinned SDK: InternalCollectionsUtilities, DequeModule and OrderedCollections.
The input inventory contains 95 upstream Swift files plus the wrapper. No
upstream source patches, SwiftPM or native Swift application compiler are used.

The public scalar API accepts caller-supplied s32 values for deque append,
prepend, indexed read, front/back removal and count. Ordered dictionary calls
cover set, lookup, removal, count and insertion-order key read. Missing values
use s64 -9223372036854775808, preserving every valid s32 input. reset clears both
collections. copy-check mutates copies and checks independence.

The Wasmtime copy-on-write probe passed. The generated Node API passed 1,800
iterations against independent JavaScript Array and Map models, plus complete
ordered-key comparison, deque draining, integer limits and reset checks. npm
and Rust archives pass Wisp validation and contain exact upstream/runtime notice
bytes. A reference-model empty-deque bug found during the first Node run is
corrected; its failure log is retained under evidence/streamed.

The original compiler startup and Binaryen split attempts exhausted roughly
2.0-2.3 GiB RSS. Their accepted blocked round-two bundle is preserved. The new
streaming transform preserves all 146,227 LLVM functions in eight modules,
sharing globals, memory and callback tables. The largest module is 16,807,404
bytes instead of 84,550,193 bytes. Aggregate bytes increase to 95,132,364. This
reduces loading memory, rather than download size.

Measured peaks with Wasmtime 49 and serial Cranelift compilation:

* Reviewed streaming preparation: 132,348 KiB.
* Cold frontend primary: 1,281,112 KiB.
* Cold LLVM shards, separately: at most 779,836 KiB.
* Small Swift program compile and cold link: 1,138,952 KiB.
* All 11 compiler-suite checks with warm cache: 694,256 KiB.
* Upstream Collections compilation with warm cache: 694,604 KiB.

The compiler suite covers generic arrays/strings, component exports, 64-bit
values, WASI I/O, 8.4 MB allocation growth and failure handling. Native
application compiler guards recorded no attempts. All source patches, manifests,
receipts, timings, fixture results and earlier OOM evidence are retained. Two
review findings about duplicate shards and aliased callback tables were fixed;
the follow-up review found no P1/P2 issues. All 29 splitter fixture records pass.

Prepare compiler artifacts explicitly before running the package recipe:

```sh
python3 /home/luap/vise-buildtools/swift/shard.py \
  --input /home/luap/vise-buildtools/llvm/dist/swift-shared/swift-frontend-llvm.so.wasm \
  --out "$PWD/.cache/swift-small/frontend-reviewed" --shards 8 --name swift-frontend
python3 packages/swift-collections/build.py --offline --out out/swift-small/swift-collections
```

Preparation builds a locked offline Rust compiler-artifact tool. It needs its
Cargo dependencies in the local registry cache. The application phase only
verifies the prepared artifacts, warms each image in a separate Wasmtime
process, then runs compiler and linker guests. It never invokes Cargo or native
transformation during application compilation. All heavy stages share
.cache/compiler-memory.lock; TMPDIR is .cache/tmp. The recipe requires 1.75 GiB
MemAvailable, including 512 MiB headroom above the measured cold primary peak.
Original installed compiler distributions remain unchanged.

WISP_SWIFT_SHARDS can select another prepared directory. WISP_SWIFT_CACHE_CONFIG
can select a Wasmtime cache configuration containing a `[cache]` section with an
absolute `directory`. Omitting it uses Wasmtime's default cache. Optional
WISP_SWIFT_PROFILE_LOG JSONL paths expand `%p` to the process ID. Set
WISP_SWIFT_HOST_BACKEND=winch-sharded to reproduce the old blocked profile.

Source archives are pinned in source.json. Swift Collections, Swift runtime,
LLVM, WASI and adapter notices retain their original bytes, both individually
and in a readable bundle. The retained Binaryen license belongs to the earlier
compiler-artifact experiments. Packaging proxies permit only offline Cargo
archive packaging, Rust version metadata and npm pack with scripts disabled.
Nothing is published to a registry.
