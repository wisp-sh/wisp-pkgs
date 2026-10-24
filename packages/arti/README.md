# Arti compatibility package

This recipe targets Arti's official `arti-client` 0.47.0 release and retains an
independent `tor-socksproto` 0.47.0 milestone. The corresponding upstream Arti CLI
release is 2.7.0. Published crates retain upstream source and licenses. GitLab
initially rejected archive access, so dependencies use the official crates.io
releases. After access recovered, the full upstream repository archive and
license files were pinned at the exact published crate revision. No Git
checkout is required.

`source.json` pins every registry archive with its crates.io SHA-256 and pins the
two checked-in Cargo lockfiles. No application source builds with native rustc.
Rust 1.99.1 runs as a WASIp3 component under Wasmtime 49.0.1. Its application and
build-script output targets WASIp1, and procedural macros target bare Wasm.
Native Cargo supplies locked metadata only.

```sh
export WISP_BUILDTOOLS_ROOT=/home/luap/vise-buildtools
export WISP_RUST=/home/luap/vise-buildtools/rust/dist/compiler
export WISP_RUST_WASMTIME=/home/luap/vise/.tools/shared-hosts/vise-wasmtime-49.0.1/wasmtime
mkdir -p "$PWD/build/arti/tmp"
export TMPDIR="$PWD/build/arti/tmp"
python3 packages/arti/build.py --out build/arti
python3 packages/arti/build.py --out build/arti-offline --offline
```

The recipe attempts both milestones and writes commands, compiler execution
receipts, logs, test results, license notices, and `report.json` beneath `--out`.
Completed runner units survive retries through `--resume`. Existing vendor trees
are checked against their pinned archive contents without extraction. The recipe
refuses altered sources. The runner's explicit `--recover-receipts` option was
used once after the restart to trust and seal the old local build receipts. This
recovery does not authenticate outputs produced before hashes were recorded.
`--collect-existing` gathers completed build receipts and reruns executable checks
without starting the compiler. It reports incomplete builds as blocked.

An offline build uses checksum-verified archives from this package's cache or
Cargo's existing registry archive cache. It performs no downloads. A missing or
corrupted archive is an error.

The SOCKS command and upstream library have now compiled and passed the protocol
smoke tests under Wasmtime. The full client remains blocked; see `report.json`.

The SOCKS command also accepts `--parse HEX` and decodes a complete proxy-side
SOCKS exchange. For example:

```sh
wasmtime run build/arti/arti-socksproto.wasm --parse 050100050100030b6578616d706c652e636f6d0050
# host=example.com port=80 version=socks5 command=SocksCmd(CONNECT) trailing-bytes=0
```

The SOCKS executable checks the actual upstream client and proxy state machines
with SOCKS5, SOCKS4a, username/password authentication, and truncated input. This
is a protocol compatibility milestone, not a Tor client. Its executable is
`arti-socksproto.wasm` when compilation and execution succeed.

The client configuration disables default features and selects Tokio with
Rustls. It must bootstrap Tor and connect to `www.torproject.org:443` to pass.
Until that succeeds the overall report remains `blocked`, and the script exits
nonzero even if the SOCKS executable passes. The full CLI, TLS handshake, Tor
network bootstrap, and filesystem persistence are not claimed from a SOCKS test.

The Rust runner patches under `patches/` allow unset custom Cargo cfg predicates
such as `tokio_unstable` to evaluate to false and place temporary Cargo metadata
files beneath the selected build output directory. They also raise Wasmtime's
compiler stack limits to accommodate typenum's recursive type checking, and
resolve dependencies whose library names differ from their package names, such
as rustls-webpki exporting webpki. This avoids assuming
that the host `/tmp` has space. These changes apply to
`rust/scripts/runner.py`; copy the same updated runner to the installed
`rust/dist/compiler/scripts/runner.py` until the next toolchain package rebuild.

The full-client networking diagnostic uses the exact selected features from the
421-unit client graph. Its first observed blocker is `libc` 0.2.191's build script,
which launches `rustc --version` through `std::process::Command`. The WASIp1
build-script host rejects subprocess creation with `Unsupported`. The failure,
Wasm executable hash, compiler command, and stderr are retained under
`client-network-preflight/` in the build output. This requires a build-script
compiler-query bridge or an explicit upstream compatibility patch. A native
build-script or application fallback is not used.

After that, Tokio's selected network features need `tokio_unstable`. Its WASIp1
TCP API accepts preopened descriptors and does not provide the outbound socket
creation Arti requires. This is a source-level porting concern, not a successful
Tor runtime test. No Tor bootstrap, connection, or complete CLI is claimed.

The SOCKS dependency `num-traits` 0.2.19 has one declared build-script patch in
`source.json`. Upstream probes `f64::total_cmp` by spawning rustc through
`autocfg`. The patched Wasm build script type-checks that expression itself and
emits `has_total_cmp` after it compiles. It does not use native Rust. Both the
original file and replacement are checksum-pinned. The archive remains intact.
The recovery receipt records the two discarded num-traits script executions and
the 40 preserved earlier executions.

`educe` 0.4.23 has a one-line token-stream compatibility patch for the SOCKS
graph. It calls `syn::parse2(input.into())` because Syn 1 removes its
`proc_macro` parsing entry point on Wasm. This preserves the upstream parse and
conversion behavior through `proc_macro2`. The original and replacement files
are pinned, and the migration preserves the 49 earlier successful executions.

The recipe serializes compiler builds with
`.cache/compiler-memory.lock`, shared with the other package builders. Set
`WISP_COMPILER_MEMORY_LOCK` to override that path. The full-client attempt was
terminated by signal 9 while compiling Syn 2 during host RAM pressure. This is
recorded separately from the reproduced libc subprocess failure. No user
processes are terminated by the recipe.

`derive-deftly-macros` 1.12.1 has a SOCKS-only crate-name patch. Its macro host
cannot read `CARGO_MANIFEST_DIR` or Cargo.toml at invocation time. The two active
callers, tor-bytes and tor-socksproto, both use the unrenamed `derive_deftly`
dependency, so the patched Wasm macro emits that verified engine path directly.
This is scoped to the pinned graph and does not provide general Cargo alias
introspection. The migration rebuilds the macro and its reexporting library,
then preserves the other 81 successful executions. Original receipts and the
replacement compiler commands stay in the evidence directory.

All pinned crate archives are included at `recipe/cache/archives/` in the output,
so the copied recipe can rebuild offline when the Rust toolchain is available.
The build output uses hard links for archives and compiled libraries when the
filesystem permits them, avoiding a second vendor tree.
