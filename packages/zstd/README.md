# Zstandard

Zstandard 1.5.7, packaged from pinned upstream sources with the
Wasm-hosted C toolchain. Verified Zstandard Component/npm runtime milestone; admitted Rust archive with native consumer build unresolved.

## Supported interface

The Component and npm runtime checks pass, including frame exchange with native
Zstandard. Native Rust consumer verification remains incomplete.

- Native Rust consumer execution remains unverified after its Cargo build timed out.
- Single standard frame, no trailing data, dictionary argument or streaming API.
- 8 MiB input/output, 9 MiB frame and 64 MiB codec workspace limits. Compression levels -5..19.

The WIT contract and wrapper sources in this directory define the exported API.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build zstd --out out/zstd-run
python3 build.py verify zstd --out out/zstd-run
python3 build.py package zstd --out out/zstd-run --dist dist/zstd-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.

## API details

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
