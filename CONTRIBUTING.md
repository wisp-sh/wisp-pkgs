# Contributing

Start with a recipe whose source language has a supported compiler in
[wisp-buildtools](https://github.com/wisp-sh/wisp-buildtools). A recipe should
pin its upstream sources and hashes, retain license notices, define a narrow
public interface and test that interface with caller-supplied data.

## Add or update a recipe

- Put source pins, wrappers, WIT, notices and build code under `packages/NAME/`.
- Add it to `build.py` and `ci/packages.json`, including its compiler dependency.
- Document its interface and limitations in its README and the support guide.
- Test valid input, errors, repeated calls and the installed generated package.
- Use fresh output directories and keep caches, logs, traces and investigation
  notes out of the source tree and release bundles.

Keep minimal regression fixtures needed by automated tests. Replace long failed
build transcripts with a focused test and a concise explanation of the behavior.

## Run checks

```sh
python3 -m unittest discover -s tests -v
python3 -m unittest discover -s packages/arti/tests -p test_recipe.py -v
python3 -m compileall -q ci cpdf build.py package_support.py verify_dist.py packages examples
```

Run the changed recipe with provisioned tools before claiming its runtime works.
A unit-test pass is not a substitute for a real Wasm build and consumer test.
