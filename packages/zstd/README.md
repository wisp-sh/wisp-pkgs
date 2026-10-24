# Zstandard

Zstandard v1.5.7, built from pinned upstream C sources with Wasmtime-hosted
Clang. The recipe combines the compression, decompression, and common sources
using upstream's single-file generator, then creates a Component and npm/Rust
archives through Wisp. `source.json` pins the archive hash. Upstream BSD/GPL,
xxHash, and linked runtime notices accompany the outputs.

The October 23 retry compiled and validated the Component, admitted the npm/Rust
archives, and passed 30 checks. The installed npm archive passed its runtime
cases, including workspace exhaustion and recovery. Frames exchanged with the
native zstd CLI decoded correctly in both directions.

The native Rust consumer's Cargo build timed out after 1,800 seconds, so its
execution remains unverified. The overall report stays blocked. The distribution
is an explicitly labeled compatibility milestone with `packageComplete: false`,
at `dist/zstd-20261023-final/zstd-1.5.7-compatibility.zip`. Its index verifies 121
artifact hashes. [The report](../../reports/zstd.json) retains
the failure alongside the successful runtime checks.

```sh
python3 build.py build zstd --out out/zstd-run
python3 build.py verify zstd --out out/zstd-run
python3 build.py package zstd --out out/zstd-run --dist dist/zstd-run
```

If the native consumer remains blocked after the Component and npm tests pass,
preserve the working milestone and diagnostics with:

```sh
python3 build.py package-compatibility zstd --out out/zstd-run --dist dist/zstd-milestone
```

Source downloads are cached under `packages/zstd/.cache`; later builds accept
`--offline`. Tool roots default to `../wisp-buildtools` and `../wisp`, with the
same overrides as the shared runner. A native `zstd` command is required for
independent interoperability testing. Native Cargo with cached dependencies
builds the Rust consumer offline. The library's C sources use Wasm-hosted Clang.

The public API has two functions:

- `compress(data: list<u8>, level: s32) -> result<list<u8>, string>`
- `decompress(data: list<u8>, max-output: u32) -> result<list<u8>, string>`

Compression accepts at most 8 MiB and levels -5..19. Level 0 selects upstream's
default level 3. Decompression accepts one standard frame of at most 9 MiB,
including frames without a declared content size. `max-output` is required and
must be at most 8 MiB. Empty payloads and an output limit of zero are supported.
Codec workspace is limited to 64 MiB; allocation failure returns a guest error.
These limits are per call, rather than a host-wide process memory limit.

The wrapper rejects trailing bytes, concatenated frames, and skippable frames.
There is no streaming API or dictionary argument. Dictionary training, legacy
decoding, and multithreaded compression are outside this build's scope.

After installing `library/node.tgz`:

```javascript
import { compress, decompress } from '@wisp/zstd';
const bytes = new TextEncoder().encode('A binary buffer can contain NUL: \0');
const frame = compress(bytes, 3);
const restored = decompress(frame, bytes.length);
```

The test scripts cover binary buffers, empty input, compression levels, size
limits, corrupt/truncated frames, repeated calls, workspace exhaustion, and
recovery after errors. They exchange frames with a separately installed native
`zstd` CLI. The recipe installs the actual npm archive and runs its checks,
then extracts the Rust crate and builds an ordinary native consumer with
`--locked --offline`. That consumer checks typed errors, instance recovery,
and frame compatibility with native zstd. Wisp's Rust guest projection is
generated separately; this does not claim a compiled Wasm Rust consumer.

Native consumer build artifacts are cached under `.cache/zstd-consumer-target`.
Use `WISP_ZSTD_CONSUMER_TARGET` to select another compatible Cargo cache or
`WISP_CONSUMER_CARGO` to select the native Cargo executable.

See [the combined consumer example](../../examples/showcase/README.md).
