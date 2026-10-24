# Full Arti blockers

Recorded status as of 2026-10-23: **blocked**. This documents the saved build
attempts; no compilation or network tests were rerun for this document.

The target is `arti-client` 0.47.0 with Tokio and Rustls, built by
Wasmtime-hosted Rust 1.99.1. The compiler host is `wasm32-wasip3`; application
and build-script outputs target `wasm32-wasip1`.

The SOCKS milestone works: `tor-socksproto` compiled, and its handshake and
parser checks passed. The full client still needs the following work.

## 1. Full-client compilation was killed during RAM pressure

The build stopped while compiling **Syn 2.0.119**. The compiler process exited
with `-9`, meaning SIGKILL. Its stderr was empty. The recorded investigation
attributes the interruption to host RAM pressure; the receipt alone does not
establish which process sent the signal or prove a compiler memory leak.

Compiler jobs now share `.cache/compiler-memory.lock`. That scheduling fix is
already implemented, but the saved full-client report still records the failed
attempt. Retry with sufficient available RAM and capture peak RSS and any host
OOM diagnostics before deciding whether compiler memory reduction is needed.

Evidence:

- [Full-client receipt](build/arti/client-build/report.json), execution 31.
- [Compiler stderr](build/arti/client-build/logs/031-compiler.stderr).
- [Recipe and memory-lock notes](packages/arti/README.md).

## 2. libc's build script requires an unsupported subprocess

A separate diagnostic followed the full client's selected Tokio dependency
features and reproduced a failure in **libc 0.2.191**. Its `build.rs` calls
`std::process::Command` to run `rustc --version`. Subprocess creation is
unsupported in this WASIp1 build-script environment. The script panics with:

```text
Failed to get rustc version: Error { kind: Unsupported, message: "operation not supported on this platform" }
```

The build script exits with code 134. This failure is independent of the
Syn SIGKILL and will need attention even when enough RAM is available.

Fix the compiler-version query through a guest/host build-script interface, or
provide a pinned libc build-script adapter using verified compiler metadata.
The shared runner is `/home/luap/vise-buildtools/rust/scripts/runner.py`, with
an installed copy at
`/home/luap/vise-buildtools/rust/dist/compiler/scripts/runner.py`.
Dependency-specific adapters belong with `packages/arti` and its source pins.

Evidence:

- [Networking dependency receipt](build/arti/client-network-preflight/report.json).
- [Build-script stderr](build/arti/client-network-preflight/logs/002-build-script.stderr).
- [libc query implementation](packages/arti/cache/client-verified-vendor/libc-0.2.191/build.rs), lines 391 to 410.
- [Diagnostic driver](packages/arti/tests/client_preflight.py).

## 3. Tokio's selected networking needs a WASI port

Source inspection of pinned **Tokio 1.54.0** identifies another obstacle after
the build-script failure. Its selected networking features require
`--cfg tokio_unstable` on WASI. Its WASIp1 networking API then relies on
preopened socket descriptors and lacks the outbound socket creation needed by
Arti's existing connection path.

The cfg flag clears a feature gate. Outbound connections still require a
socket-capable WASI target/host integration and corresponding Arti/Tokio
adaptation. This is a source-level porting finding: the saved diagnostic
stopped in libc before reaching a Tokio compilation or networking test.

Evidence:

- [Tokio's WASI support notes](packages/arti/cache/client-verified-vendor/tokio-1.54.0/src/lib.rs), lines 460 to 471.
- [Selected dependency features](build/arti/client-build/report.json), `compilationUnits`.
- [Client manifest](packages/arti/client/Cargo.toml).

## Required acceptance after those fixes

The full-client binary has not completed compilation. Tor bootstrap, TLS,
outbound connectivity, and filesystem persistence therefore remain unverified;
there is no recorded runtime failure identifying a specific TLS or storage bug.

The current [client entry point](packages/arti/client/src/main.rs) must execute
`TorClient::create_bootstrapped`, connect through Tor to
`www.torproject.org:443`, and print its success message. Run that test under
Wasmtime with the required network and storage capabilities. Keep the overall
package blocked until it succeeds.

The authoritative saved status is [build/arti/report.json](build/arti/report.json).
