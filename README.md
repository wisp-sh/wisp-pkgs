# Wisp packages

Recipes for building upstream libraries and commands with Wisp's Wasm-hosted
compilers. Each recipe pins its sources, adapts the supported interface, and
checks the resulting package before it can be released.

This project is in early development (pre-alpha). Package formats and interfaces
may change. See [package support](docs/package-support.md) for tested features
and current limitations, including the incomplete Arti and Zstandard recipes.

## Build a package

Clone [Wisp](https://github.com/wisp-sh/wisp) and
[wisp-buildtools](https://github.com/wisp-sh/wisp-buildtools) alongside this repo,
then follow the [compiler setup guide](docs/recipes.md). Linux x86_64 is the
current CI build platform.

```sh
python3 build.py list
python3 build.py build sqlite --out out/sqlite-run
python3 build.py verify sqlite --out out/sqlite-run
python3 build.py package sqlite --out out/sqlite-run --dist dist/sqlite-run
```

A package ZIP includes its runtime artifacts, source recipe, notices and a
verification summary with artifact hashes. Build logs and diagnostic reports
remain local. CPDF uses its own [command package recipe](cpdf/README.md).

## Packages and releases

The [support guide](docs/package-support.md) covers all 17 library recipes.
[Build instructions](docs/recipes.md) describe tool selection, offline builds
and output verification. [CI and releases](docs/publishing.md) explains how
maintainers build and publish a versioned package.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) to add a recipe or run checks.

## License

Wisp-authored code uses Apache-2.0. Upstream packages and compiler/runtime
components retain their own licenses. Every distribution must retain their
source obligations and notices; see each recipe's source lock and license files.
