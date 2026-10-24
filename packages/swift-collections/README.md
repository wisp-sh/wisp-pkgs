# Swift Collections

Swift Collections 1.1.4, packaged from pinned upstream sources with the
Wasm-hosted Swift toolchain. Complete upstream DequeModule and OrderedCollections with a caller-supplied stateful API.

## Supported interface

The interface described here has passed its package runtime checks.

- Scalar WIT API covers deque and ordered dictionary operations; SwiftPM and compiler plugins remain outside this compiler profile.

The WIT contract and wrapper sources in this directory define the exported API.

## Build and verify

Run from the repository root with the compiler packages provisioned:

```sh
python3 build.py build swift-collections --out out/swift-collections-run
python3 build.py verify swift-collections --out out/swift-collections-run
python3 build.py package swift-collections --out out/swift-collections-run --dist dist/swift-collections-run
```

See [compiler setup and offline builds](../../docs/recipes.md). Use a fresh
output directory. Upstream archives and their digests are pinned in
[source.json](source.json); license notices are retained in the distribution.

## Prepare the streamed compiler

Install the `swift` and `llvm-swift` compiler packages, then prepare the frontend
shards before building Collections. From this repository's root:

```sh
export WISP_COMPILER_MEMORY_LOCK="$PWD/.cache/compiler-memory.lock"
python3 ../wisp-buildtools/swift/shard.py \
  --input ../wisp-buildtools/llvm/dist/swift-shared/swift-frontend-llvm.so.wasm \
  --out "$PWD/.cache/swift-small/frontend-reviewed" --shards 8
export WISP_SWIFT_HOST_BACKEND=streamed
export WISP_SWIFT_SHARDS="$PWD/.cache/swift-small/frontend-reviewed"
```

`WISP_SWIFT_SHARDS` can point to a prepared cache elsewhere. See the buildtools
[Swift compiler guide](https://github.com/wisp-sh/wisp-buildtools/blob/main/swift/README.md)
for compiler image preparation and resource requirements.
