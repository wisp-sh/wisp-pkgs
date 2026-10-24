# Package support

The status below describes the tested package interface. It does not imply that
all upstream APIs or all features of the source language work in Wasm.
[Compiler support](https://github.com/wisp-sh/wisp-buildtools/blob/main/docs/language-support.md)
is documented separately. See [CPDF](../cpdf/README.md) for the OCaml command package.

## [Arti](../packages/arti/README.md)

Rust, version `0.47.0`. Incomplete.

tor-socksproto executable and upstream Rust library compatibility milestone.

- Full Tor client is incomplete.
- Full-client compilation received SIGKILL under memory pressure.
- The selected libc build script separately reproduces unsupported WASI subprocess execution when querying rustc --version.
- Tor bootstrap and connectivity remain unverified; networking needs further porting assessment.

## [gojq](../packages/gojq/README.md)

Go, version `0.12.17`. Validated package interface.

WASIp1 CLI, query component, and npm/Rust packages.

## [markdown-it](../packages/markdown-it/README.md)

JavaScript, version `15.0.3`. Validated package interface.

Markdown component and npm/Rust packages.

- Compiler initialization is deferred until the first export call; verified in Node without JSPI.

## [pugixml](../packages/pugixml/README.md)

C++, version `1.16`. Validated package interface.

XML/XPath component and npm/Rust packages.

- Built without C++ exceptions or STL; XPath remains enabled.

## [SQLite](../packages/sqlite/README.md)

C, version `3.54.0`. Validated package interface.

SQL query component and npm/Rust packages.

- Fresh in-memory database per call; no persistence, extensions, WAL, or threading.

## [as-bignum](../packages/as-bignum/README.md)

AssemblyScript, version `0.3.1`. Validated package interface.

Caller-supplied u128 arithmetic, checked arithmetic and decimal conversion.

- u128/safe.u128 subset; checked failures trap and require a new instance.

## [Grain-Toml](../packages/grain-toml/README.md)

Grain, version `06e991c9378d05b6c9f461a5f41eb73dfba19d5c`. Validated package interface.

Caller-supplied TOML parsing to JSON.

- Scalar Unicode buffer API; upstream duplicate-key/date-validation limits remain.
- JSON cannot retain every TOML numeric type or non-finite number.

## [jsony](../packages/jsony/README.md)

Nim, version `1.1.6`. Validated package interface.

Generic and typed JSON parsing and serialization.

- Typed schema is name:string, values:list<s32>, enabled:bool; upstream parsing policy applies.

## [jsoup](../packages/jsoup/README.md)

Java, version `1.17.2`. Validated package interface.

Caller-supplied HTML parsing and CSS text selection.

- Scalar Unicode buffer API; no HTTP fetching, filesystem parsing, XPath or serialization.

## [Kotlin immutable collections](../packages/kotlinx-collections-immutable/README.md)

Kotlin, version `0.3.8`. Validated package interface.

Persistent signed-integer lists and hash maps.

- Scalar handle API; bounded snapshot count and explicit reset; Kotlin generic object bindings are outside scope.

## [Python-Markdown](../packages/python-markdown/README.md)

Python, version `3.9.0`. Validated package interface.

Caller-supplied Markdown and eleven bundled extensions.

- JSON request through string WIT; no arbitrary third-party plugins or file API.
- WASI 0.2.9 reactor has no inherited network or filesystem preopens; generated hosts deny TCP, UDP and DNS.

Raw HTML in Python-Markdown output is preserved. Consumers displaying untrusted
Markdown in a web page must sanitize the rendered HTML.

## [Swift Collections](../packages/swift-collections/README.md)

Swift, version `1.1.4`. Validated package interface.

Complete upstream DequeModule and OrderedCollections with a caller-supplied stateful API.

- Scalar WIT API covers deque and ordered dictionary operations; SwiftPM and compiler plugins remain outside this compiler profile.

## [yaml](../packages/yaml/README.md)

TypeScript, version `2.8.1`. Validated package interface.

Caller-supplied YAML/JSON conversion and multi-document streams.

- JSON-compatible data subset, bounded alias expansion, no filesystem, network or async API.

## [zig-clap](../packages/zig-clap/README.md)

Zig, version `0.12.0`. Validated package interface.

Caller-supplied argument-list parser.

- Fixed command grammar; bounded argument count and input storage.

## [ts-rust](../packages/ts-rust/README.md)

Rust, version `0.7.0`. Validated package interface.

Complete upstream ts_wasm compiler, original Node/browser API, Wasmtime filesystem host and Rust target libraries.

- Custom ts_host filesystem imports require the included Wasmtime host or upstream JS API. This is a core Wasm package, with no WIT Component or generated Wisp library claimed.
- Upstream requires a fresh instance for each compiler request; watch, profiling and JSON diagnostics with build mode are unsupported.
- The upstream protected Go/Query/Hono acceptance suites and browser runtimes are not validated by this package.

## [Zstandard](../packages/zstd/README.md)

C, version `1.5.7`. Incomplete.

Verified Zstandard Component/npm runtime milestone; admitted Rust archive with native consumer build unresolved.

- Native Rust consumer execution remains unverified after its Cargo build timed out.
- Single standard frame, no trailing data, dictionary argument or streaming API.
- 8 MiB input/output, 9 MiB frame and 64 MiB codec workspace limits. Compression levels -5..19.

## [QR Code generator](../packages/qrcodegen/README.md)

C, version `1.8.0`. Unverified recipe.

QR SVG Component and npm/Rust package recipe.

- No successful build or admission recorded after command-host failures.
