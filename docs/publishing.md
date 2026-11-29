# CI and releases

Pushes and pull requests run recipe checks and build affected packages. Changes
to shared runner code select all recipes. Maintainers can run one recipe or all
from the Actions page:

```sh
gh workflow run packages.yml -f package=sqlite
gh workflow run packages.yml -f package=all
```

The build uses pinned Wisp and buildtools Actions to provision the CLI, matching
worker, library generators and application compiler dependencies. LLVM recipes
restore the verified bootstrap release built by `wisp-buildtools`. When changing
the buildtools pin, run its **Publish LLVM bootstrap** workflow with the new
commit before updating this repository. LLVM recipes require an Ubuntu 24.04
x86-64 runner to match the bootstrap's ABI. Package CI does not rebuild Clang or LLVM.
Package CI runs the recipe's runtime checks and verifies every artifact before
preparing a package.
Arti, Zstandard and qrcodegen are experimental jobs until their complete recipe
passes. Release builds require all checks to pass regardless of that label.

## Publish a version

1. Review the recipe's source lock, interface, license notices and support notes.
2. Push the change and check its CI result.
3. Publish a GitHub Release tagged `NAME-vVERSION`, matching `source.json` exactly.

Examples are `sqlite-v3.54.0`, `pugixml-v1.16`, and `ts-rust-v0.7.0`.
Grain-Toml uses its pinned upstream commit as the version. CPDF's release tag is
`cpdf-v2.9.2`, matching `cpdf/source.lock.json`.

For library recipes, the workflow uploads a verified `NAME-VERSION.package.zip`
to Wisp's downloads. The ZIP includes runtime artifacts, notices, the recipe and
a verification summary. CPDF uploads its corresponding source and WASI command
archives. The upload job runs separately from the build and verifies the exact
immutable CI artifact using GitHub OIDC. Only matching release events can upload.
A push, pull request or manual dispatch produces no publication.

These are downloadable bundles. Their nested npm/Rust archives are not submitted
to external registries by this workflow. ts-rust keeps its core Wasm ABI and
custom host requirements; uploading it does not make it a Component library.

## Build resources

Cold compiler bootstrap can take hours and substantial disk and memory. Jobs
have a six-hour timeout. Manual builds accept a JSON `runner` label array;
maintainers can set `WISP_PACKAGE_RUNNER` to select a larger build runner for
pushes and releases. The isolated upload job uses a GitHub-hosted runner.
The default runner does not guarantee enough resources for every compiler.

Build logs remain in the CI run. Diagnostic files are not uploaded as public
CI artifacts or included in release ZIPs.
Server operator configuration is maintained with the server, independently
of recipe source and user-facing packages.
