# Publish pre-alpha command packages through Wisp CI

The CPDF recipe builds a WASI command, not a component library with generated
registry bindings. A published GitHub Release builds and verifies the command,
then uploads its command and corresponding source archives to Wisp's downloads.
The GitHub repositories remain private. The resulting downloadable archives are
public and include CPDF/CamlPDF source and license notices.

Wisp is pre-alpha. Package formats and publication interfaces may change.

## Operator setup

The committed workflow pins `wisp-sh/wisp-buildtools`' CPDF build action and
`wisp-sh/wisp-server`'s reusable uploader by full commit. Enable organization-wide
private Action access in both provider repositories. That permits GitHub to
fetch the pinned action code without a cross-repository token in this repo.

Use these non-secret publication settings on the Wisp web service:

```sh
WISP_PACKAGE_REPOSITORY_ID=1432367658
WISP_PACKAGE_WORKFLOW_SHA=91067a9b8798e290a1b971f6116b1c92edb6ba62
```

Also configure:

- Its normal Convex service secret and private S3 bucket settings.
- `WISP_PACKAGE_REPOSITORY_ID`, the immutable numeric ID returned by
  `gh api repos/wisp-sh/wisp-pkgs --jq .id`.
- `WISP_PACKAGE_WORKFLOW_SHA`, the full server commit pinned after `@` in
  `.github/workflows/publish.yml`.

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

## Recovered library recipes

The recipes under `packages/` are included with their source pins, notices,
patches, local packaging runner and historical reports. See [package support](recovered-packages.md).
The CPDF workflow does not publish these ZIP bundles, generated Component
libraries, npm/Rust packages or the ts-rust core Wasm package. The command upload
endpoint accepts corresponding source and WASI command archives, so these
library formats need a separate workflow and compatible server admission path.
No release tag for a recovered recipe currently triggers a server upload.
