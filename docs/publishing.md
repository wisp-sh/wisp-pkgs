# Publish pre-alpha packages through Wisp CI

A published `PACKAGE-vVERSION` GitHub Release builds and verifies the selected
recipe, then uploads its distribution to Wisp's downloads. CPDF publishes its
command and corresponding source archives. The 17 recipes under `packages/`
use a ZIP with the built artifacts, report, notices and source recipe.
The GitHub repositories remain private. The resulting downloadable archives are
public and include CPDF/CamlPDF source and license notices.

Wisp is pre-alpha. Package formats and publication interfaces may change.

## Operator setup

The workflows pin build actions in `wisp-sh/wisp` and `wisp-sh/wisp-buildtools`,
and the reusable uploader in `wisp-sh/wisp-server`, by full commit. Enable
organization-wide private Action access in all three provider repositories.
That permits GitHub to fetch the pinned action code without a cross-repository token in this repo.

Use these non-secret publication settings on the Wisp web service:

```sh
WISP_PACKAGE_REPOSITORY_ID=1432367658
WISP_PACKAGE_WORKFLOW_SHA=ff9b1e5295afc4d3aca35512b1236a7205a2611d
```

Also configure:

- Its normal Convex service secret and private S3 bucket settings.
- `WISP_PACKAGE_REPOSITORY_ID`, the immutable numeric ID returned by
  `gh api repos/wisp-sh/wisp-pkgs --jq .id`.
- `WISP_PACKAGE_WORKFLOW_SHA`, the full server commit pinned after `@` in
  both `.github/workflows/publish.yml` and `recipe.yml`.

This route needs no GitHub App installation, user session, administrator token,
registry credentials or build-runtime catalog. It verifies GitHub's signed OIDC
token against the exact repository ID/name, reusable workflow ref/SHA,
GitHub-hosted runner, release event and version tag. Ordinary library publishing
continues to use the server's separate public-repository setup.

## Release a package

1. Update and review `cpdf/source.lock.json`. Build outputs stay ignored by Git.
2. Commit and push the recipe. Push/PR checks verify recipe syntax and the locked
   manifest without publishing anything.
3. Publish a GitHub Release with the tag `cpdf-v2.9.2`, matching the lock's version.
   A draft release does not publish the command. Repeating the run with identical
   bytes and source commit is idempotent; changing a published version is rejected.
4. Check the build and upload jobs, then download the two archives from the WASI
   command packages section at `https://wisp.codes/downloads`.

The build starts from pinned compiler/bootstrap sources on Linux x86_64. It can
take hours on a cold runner. It runs compiler stages inside Wasm, verifies PDF
operations and the command Component, packages the corresponding source archive,
and validates and executes the extracted final distribution. Build jobs have no
OIDC permission or publishing secrets. A second job on a fresh runner downloads
the exact immutable GitHub artifact ID, checks every declared hash and uploads
only inert bytes. It never extracts archives or executes package-provided code.

The uploader requires exactly `cpdf-VERSION.sources.tar.gz`,
`cpdf-VERSION.wasi.tar.gz` and `package-downloads.json`. Sources upload before the
runnable archive. Both client and API limit each archive to 256 MiB. Completion
streams the stored bytes to verify length and SHA-256 before registering an
immutable download with source commit and GitHub run provenance. The public
download route returns short-lived signed S3 links.

## Local verification

```sh
python3 cpdf/fetch.py
python3 cpdf/build.py --buildtools ../wisp-buildtools
python3 cpdf/verify.py
python3 cpdf/package.py --buildtools ../wisp-buildtools
python3 cpdf/verify_archive.py --run
python3 cpdf/prepare_ci.py --out /path/to/fresh/upload-directory
```

Set `WISP_WORKER` to a matching current Wisp worker, or configure the
exception-capable Wasmtime host described in [CPDF's README](../cpdf/README.md).
No local verification step publishes to the server.

## Recovered package CI

[packages.yml](../.github/workflows/packages.yml) selects affected recipes for
pushes and pull requests. Changes to the shared runner, compiler catalog or
workflow select all 17. [recipe.yml](../.github/workflows/recipe.yml) runs one
recipe with no OIDC permission or publishing secrets in the build job.

The pinned Wisp action builds the CLI and matching worker and installs locked
Node/JCO generators. The buildtools action computes compiler dependencies,
installs checksum-pinned prerequisites and builds the compiler packages. Swift
also prepares its streamed compiler shards. Each application recipe executes
its runtime checks through the configured Wasm compiler and hosts. Compiler
bootstrap and native consumer tests remain separate from application compilation.

The CI preparer requires a passing fresh report, checks its name/version and
every artifact hash, packages the ZIP, then checks CRCs, embedded report status,
artifact hashes/sizes and completion metadata. It rejects blocked results,
changed artifacts, version mismatches and files larger than 256 MiB. Build
reports and failure diagnostics are retained independently of publishable files.
Arti, Zstandard and qrcodegen are experimental during push/PR/manual builds.
A release build fails if any required step fails, including experimental recipes.
No compatibility or blocked-attempt bundle is uploaded as a release package.

Run a build without publishing from the Actions page, or with:

```sh
gh workflow run packages.yml --repo wisp-sh/wisp-pkgs -f package=sqlite
gh workflow run packages.yml --repo wisp-sh/wisp-pkgs -f package=all
```

Cold compiler builds can take hours and need substantial disk and memory. Manual
builds accept a `runner` JSON array for larger runners, for example the labels of
an organization-managed build machine. Set the non-secret repository variable
`WISP_PACKAGE_RUNNER` to a JSON label array to choose a larger build runner for
pushes and releases too. The separate upload job always uses a GitHub-hosted
runner. The default `ubuntu-24.04` job frees unused SDK disk space before building;
it has a six-hour timeout. CI does not claim every cold build fits that runner.

Publish a release using the exact version in `packages/NAME/source.json`:

- `sqlite-v3.54.0`
- `pugixml-v1.16`
- `grain-toml-v06e991c9378d05b6c9f461a5f41eb73dfba19d5c`
- `ts-rust-v0.7.0`

Only the matching recipe runs for a release. The upload job receives the exact
immutable artifact ID from that build and executes the server's pinned uploader
on a fresh runner. Its input directory contains exactly
`NAME-VERSION.package.zip` and `package-downloads.json`. The uploader hashes inert
bytes, validates names/sizes and checks the release tag before requesting OIDC.
The server verifies the repository ID/name, approved workflow SHA, release tag,
stored length and SHA-256, then registers an immutable download. It never
extracts or executes the ZIP. The private source repositories stay private;
the uploaded bundle becomes a public download.

These are downloadable package bundles. Publishing them does not submit their
nested npm/Rust archives to external registries or change the support status
recorded by the build. A ts-rust ZIP retains its core Wasm host requirements.
No upload occurs for a push, pull request or workflow dispatch.

Local preparation after a successful build:

```sh
python3 ci/run.py prepare --package sqlite --out out/run-01 --upload /tmp/sqlite-upload
```

Deploy the updated server code and set `WISP_PACKAGE_WORKFLOW_SHA` to the exact
commit above before publishing ZIP releases. The same updated uploader continues
to accept CPDF's existing command/source pair.
