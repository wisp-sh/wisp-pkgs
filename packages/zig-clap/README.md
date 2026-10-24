# zig-clap 0.12.0

This package compiles Hejsil's real argument parser to a Component Model library.
The public `parse(argv: list<string>) -> string` API accepts argv without the
executable name and returns JSON. The supported command grammar is:

```
-h, --help          count help flags
-v, --verbose       count verbose flags
-n, --count <i32>   optional signed 32 bit count
--name <str>        optional Unicode name
<str>...            positional arguments
```

Short flag chaining, attached short values, equals assignment, `--` termination,
and upstream errors retain zig-clap behavior. Successful JSON has `help`,
`verbose`, `count`, `name`, and `positionals`. Errors return `{"error":"NAME"}`.
Up to 256 arguments and 1 MiB of lowered input storage are supported. Larger
canonical allocations trap. Parse scratch storage is bounded at 2 MiB. The
component has one synchronous call at a time. Input strings are already split
argv, so this API does not implement shell quoting or command execution.

```sh
python3 packages/zig-clap/build.py --out out/round2/zig-clap
python3 packages/zig-clap/build.py --out out/round2/zig-clap --offline
```

The official tagged release archive is SHA-256 pinned in source.json. Its
minimum compiler is Zig 0.16 development; installed Zig 0.17.0 accepts the parser
through local imports after replacing two removed array-repeat expressions in
upstream test declarations. upstream.patch records the equivalent @splat forms.
The port also uses Zig 0.17 reflection field names and attributes. These edits
preserve the argument grammar and allocation capacity. No Zig package manager is needed. Both application stages
run under Wasmtime: the installed upstream Zig bootstrap frontend emits C, and
the separate Clang/LLD component compiles and links it. No native application
compiler is allowed. The frontend uses ReleaseSmall and the backend uses O0.
`--memory-runtime` adds byte-loop memcpy, memmove, memset and memcmp support
compiled by the guest backend. The staged Zig C header returns zero for Wasm
allocator return-address diagnostics, which have no native stack address. The
installed Zig header stays pinned. generated.zig.h retains the staged header.
The recipe serializes compilation with the workspace compiler-memory.lock and
uses .cache/tmp. `compiler.patch` records runner changes for low memory JIT
settings and an explicit SHA-256 backend override. The default compiler pin
remains enforced without that option. This recipe pins the already source-built
Clang backend from compiler-bootstrap.json, which records native bootstrap
commands, source hashes, shared LLVM inputs, and checks. It does not rebuild
Clang or claim that its native bootstrap was Wasm hosted.

Outputs include component.wasm, its WIT and manifest, core.wasm, emitted
upstream C, compiler receipts, logs, licenses, and validated npm and Rust
archives. `library/node/index.js` exports `parse`. For example:

```js
const result = JSON.parse(parse(['-vv', '--count=-42', '--name', '世界', 'a.txt']));
// {help:0, verbose:2, count:-42, name:'世界', positionals:['a.txt']}
```

smoke.mjs tests caller input, upstream-style argument vectors, integer overflow,
missing values, Unicode, quotes, empty arguments, end of options, and repeated
success/error calls in one component instance. report.json is atomically written
on success or failure. `--reuse-component` verifies the prior receipt and inputs
before rerunning packaging and API tests.

MIT licenses for zig-clap and Zig, backend compilation notices, and adapter
notices are retained under licenses and inside both library archives. The
freestanding output has no linked libc and needs no WASI adapter.

Wisp packages Rust with native `cargo package --offline --no-verify` and npm
with `npm pack --json --ignore-scripts`. Restricted proxies allow only those
archive commands and Rust version metadata. All application compiler commands
remain blocked on the host. host-packaging.log records allowed commands.
