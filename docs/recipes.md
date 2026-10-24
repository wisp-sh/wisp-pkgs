# Building packages

Use Linux x86_64, Python 3.13 or newer, and provisioned compiler packages from
[wisp-buildtools](https://github.com/wisp-sh/wisp-buildtools). Library packaging
also needs the Wisp CLI and matching worker, pinned Node/JCO generators, and
native Cargo for metadata and archive generation. Follow the buildtools README
for compiler bootstrap requirements. Bootstrapping a compiler may use native
tools; the application source compiles through its Wasm-hosted compiler.

## Select tools

A sibling layout works without repository path overrides:

```text
workspace/
  wisp/
  wisp-buildtools/
  wisp-pkgs/
```

Set `WISP_ROOT` and `WISP_BUILDTOOLS_ROOT` for a different layout. Explicit
settings such as `WISP_CLI`, `WISP_WORKER`, `WISP_NODE`, `WISP_JCO`, `WISP_WASMTIME`,
`WISP_RUST` and `WISP_CLANG` override defaults. Use the environment from your
provisioned tool installation; the recipes do not install every compiler for you.
Existing directories named `vise` and `vise-buildtools` are supported locally.

## Build, check and package

Run commands from the repository root:

```sh
python3 build.py list
python3 build.py build sqlite pugixml --out out/run-01
python3 build.py verify sqlite pugixml --out out/run-01
python3 build.py package sqlite pugixml --out out/run-01 --dist dist/run-01
python3 verify_dist.py dist/run-01/*.zip --index dist/run-01/index.json
```

Use a fresh output directory for a new build. After sources have been fetched,
`--offline` requires the cached archives and checks their pinned hashes.
Compiler runs share `.cache/compiler-memory.lock` to bound concurrent memory use.
Some compilers need substantial memory, disk and bootstrap time; see their
buildtools documentation and the package's README.

`build` fetches sources, compiles and runs the recipe's runtime checks. `verify`
checks the saved passing report and every declared artifact hash; it does not
repeat runtime execution. `package` repeats verification and creates a ZIP and
SHA-256 sidecar. The ZIP has runtime artifacts, source recipe, license notices
and a verification summary. Compiler logs, process traces and development
evidence are excluded. Full build diagnostics stay in the local output directory.

A failed report cannot produce a successful package. `package-compatibility`
and `package-attempt` can preserve incomplete local milestones with explicit
incomplete metadata; these cannot be uploaded by the release workflow.

[CPDF](../cpdf/README.md) uses separate commands to build its OCaml runtime,
verify PDF operations and produce the command/source archive pair.
