# Recovered package support

> Pre-alpha. A passing result covers the interface below, not the entire upstream
> project or every feature of its implementation language.

The imported results were recorded on 2026-10-23. They describe 14 completed
packages, two incomplete compatibility milestones and one unverified recipe.
CPDF is maintained separately in [its recipe](../cpdf/README.md).

This import contains current recipe files, including previously uncommitted
work, source pins, wrappers, patches, notices, tests and the combined consumer
example. It imports no old Git commits. The original workspace remains intact.

[results.json](../results.json) retains the accepted archive names, byte counts
and SHA-256 values. The archives themselves, downloaded sources and build outputs
are excluded from Git. `originalReport` records each report's former output path;
`report` links to its preserved JSON here. Paths inside reports are historical
and refer to the original build workspace. These reports are evidence, not a
substitute for rebuilding and verifying artifacts on a fresh checkout.

## Package interfaces and limits

### arti

[Recipe](../packages/arti/README.md). Language: Rust. Version: `0.47.0`.
Recorded status: **blocked**.

tor-socksproto executable and upstream Rust library compatibility milestone.

- Full Tor client is incomplete.
- Full-client compilation received SIGKILL under memory pressure.
- The selected libc build script separately reproduces unsupported WASI subprocess execution when querying rustc --version.
- Tor bootstrap and connectivity remain unverified; networking needs further porting assessment.

[Saved report](../reports/arti.json).

### gojq

[Recipe](../packages/gojq/README.md). Language: Go. Version: `0.12.17`.
Recorded status: **passed**.

WASIp1 CLI, query component, and npm/Rust packages.

[Saved report](../reports/gojq.json).

### markdown-it

[Recipe](../packages/markdown-it/README.md). Language: JavaScript. Version: `15.0.3`.
Recorded status: **passed**.

Markdown component and npm/Rust packages.

- Compiler initialization is deferred until the first export call; verified in Node without JSPI.

[Saved report](../reports/markdown-it.json).

### pugixml

[Recipe](../packages/pugixml/README.md). Language: C++. Version: `1.16`.
Recorded status: **passed**.

XML/XPath component and npm/Rust packages.

- Built without C++ exceptions or STL; XPath remains enabled.

[Saved report](../reports/pugixml.json).

### sqlite

[Recipe](../packages/sqlite/README.md). Language: C. Version: `3.54.0`.
Recorded status: **passed**.

SQL query component and npm/Rust packages.

- Fresh in-memory database per call; no persistence, extensions, WAL, or threading.

[Saved report](../reports/sqlite.json).

### as-bignum

[Recipe](../packages/as-bignum/README.md). Language: AssemblyScript. Version: `0.3.1`.
Recorded status: **passed**.

Caller-supplied u128 arithmetic, checked arithmetic and decimal conversion.

- u128/safe.u128 subset; checked failures trap and require a new instance.

[Saved report](../reports/as-bignum.json).

### grain-toml

[Recipe](../packages/grain-toml/README.md). Language: Grain. Version: `06e991c9378d05b6c9f461a5f41eb73dfba19d5c`.
Recorded status: **passed**.

Caller-supplied TOML parsing to JSON.

- Scalar Unicode buffer API; upstream duplicate-key/date-validation limits remain.
- JSON cannot retain every TOML numeric type or non-finite number.

[Saved report](../reports/grain-toml.json).

### jsony

[Recipe](../packages/jsony/README.md). Language: Nim. Version: `1.1.6`.
Recorded status: **passed**.

Generic and typed JSON parsing and serialization.

- Typed schema is name:string, values:list<s32>, enabled:bool; upstream parsing policy applies.

[Saved report](../reports/jsony.json).

### jsoup

[Recipe](../packages/jsoup/README.md). Language: Java. Version: `1.17.2`.
Recorded status: **passed**.

Caller-supplied HTML parsing and CSS text selection.

- Scalar Unicode buffer API; no HTTP fetching, filesystem parsing, XPath or serialization.

[Saved report](../reports/jsoup.json).

### kotlinx-collections-immutable

[Recipe](../packages/kotlinx-collections-immutable/README.md). Language: Kotlin. Version: `0.3.8`.
Recorded status: **passed**.

Persistent signed-integer lists and hash maps.

- Scalar handle API; bounded snapshot count and explicit reset; Kotlin generic object bindings are outside scope.

[Saved report](../reports/kotlinx-collections-immutable.json).

### python-markdown

[Recipe](../packages/python-markdown/README.md). Language: Python. Version: `3.9.0`.
Recorded status: **passed**.

Caller-supplied Markdown and eleven bundled extensions.

- JSON request through string WIT; no arbitrary third-party plugins or file API.
- WASI 0.2.9 reactor has no inherited network or filesystem preopens; generated hosts deny TCP, UDP and DNS.

[Saved report](../reports/python-markdown.json).

### swift-collections

[Recipe](../packages/swift-collections/README.md). Language: Swift. Version: `1.1.4`.
Recorded status: **passed**.

Complete upstream DequeModule and OrderedCollections with a caller-supplied stateful API.

- Scalar WIT API covers deque and ordered dictionary operations; SwiftPM and compiler plugins remain outside this compiler profile.

[Saved report](../reports/swift-collections.json).

### yaml

[Recipe](../packages/yaml/README.md). Language: TypeScript. Version: `2.8.1`.
Recorded status: **passed**.

Caller-supplied YAML/JSON conversion and multi-document streams.

- JSON-compatible data subset, bounded alias expansion, no filesystem, network or async API.

[Saved report](../reports/yaml.json).

### zig-clap

[Recipe](../packages/zig-clap/README.md). Language: Zig. Version: `0.12.0`.
Recorded status: **passed**.

Caller-supplied argument-list parser.

- Fixed command grammar; bounded argument count and input storage.

[Saved report](../reports/zig-clap.json).

### ts-rust

[Recipe](../packages/ts-rust/README.md). Language: Rust. Version: `0.7.0`.
Recorded status: **passed**.

Complete upstream ts_wasm compiler, original Node/browser API, Wasmtime filesystem host and Rust target libraries.

- Custom ts_host filesystem imports require the included Wasmtime host or upstream JS API. This is a core Wasm package, with no WIT Component or generated Wisp library claimed.
- Upstream requires a fresh instance for each compiler request; watch, profiling and JSON diagnostics with build mode are unsupported.
- The upstream protected Go/Query/Hono acceptance suites and browser runtimes are not validated by this package.

[Saved report](../reports/ts-rust.json).

### zstd

[Recipe](../packages/zstd/README.md). Language: C. Version: `1.5.7`.
Recorded status: **blocked**.

Verified Zstandard Component/npm runtime milestone; admitted Rust archive with native consumer build unresolved.

- Native Rust consumer execution remains unverified after its Cargo build timed out.
- Single standard frame, no trailing data, dictionary argument or streaming API.
- 8 MiB input/output, 9 MiB frame and 64 MiB codec workspace limits. Compression levels -5..19.

[Saved report](../reports/zstd.json).

### qrcodegen

[Recipe](../packages/qrcodegen/README.md). Language: C. Version: `1.8.0`.
Recorded status: **unverified**.

QR SVG Component and npm/Rust package recipe.

- No successful build or admission recorded after command-host failures.

## Build and publication boundaries

Use [the build guide](recipes.md) to run the recipes with provisioned compiler
packages. Wisp-named sibling checkouts are preferred; existing `vise` and
`vise-buildtools` directories remain supported. Explicit `WISP_ROOT` and
`WISP_BUILDTOOLS_ROOT` settings override discovery. Compiler artifacts still
retain some historical directory names and patch filenames.

Push/PR CI runs syntax checks and packaging tests, then builds affected recipes
with provisioned pinned compilers. Shared runner changes select all 17 recipes.
Manual dispatch can select one recipe or all, and can use a larger runner for
heavy compiler builds. CI retains build reports and failure logs. Arti,
Zstandard and qrcodegen are experimental jobs; they must pass before publishing.

Matching `PACKAGE-vVERSION` GitHub Releases build and publish verified complete
ZIPs through the server's OIDC downloads route. CPDF keeps its separate
command/source archive workflow. ZIPs retain the supported interface and
limitations from their build report. Publishing a ZIP makes it a server download;
it does not publish the nested archives to external npm or Cargo registries.
The historical results here remain unchanged and record `registryPublished: false`.
See [CI publication](publishing.md) for setup and release tags.

The [combined QR/compression example](../examples/showcase/README.md) is also
included, with its unverified status retained. [Arti blockers](../blockers.md)
describes the remaining compiler and networking work for the full Tor client.
