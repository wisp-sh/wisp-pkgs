#!/usr/bin/env python3
"""Create CPDF's source and WASI distribution archives with hash inventories."""
from __future__ import annotations

import argparse
import contextlib
import gzip
import hashlib
import io
import json
from pathlib import Path
import shutil
import tarfile

ROOT = Path(__file__).resolve().parent


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


@contextlib.contextmanager
def archive(path):
    with path.open('wb') as raw, gzip.GzipFile(filename='', fileobj=raw, mode='wb', mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode='w') as output:
            yield output


def add(output, name, contents, executable=False):
    item = tarfile.TarInfo(name)
    item.size = len(contents)
    item.mode = 0o755 if executable else 0o644
    output.addfile(item, io.BytesIO(contents))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--buildtools', type=Path, default=ROOT.parent.parent / 'wisp-buildtools')
    args = parser.parse_args()
    tools = args.buildtools.resolve()
    lock = json.loads((ROOT / 'source.lock.json').read_text())
    dist = ROOT / 'dist'
    verification = json.loads((dist / 'verification.json').read_text())
    if not verification['passed']:
        raise ValueError('Run verify.py successfully before packaging.')
    for name, expected in verification['sha256'].items():
        if digest(dist / name) != expected:
            raise ValueError(f'Verified CPDF artifact changed: {name}')
    version = lock['version']
    sources = dist / f'cpdf-{version}.sources.tar.gz'
    source_root = f'cpdf-{version}-source'
    with archive(sources) as output:
        for name in ('README.md', 'build.py', 'fetch.py', 'verify.py', 'package.py', 'run.py', 'verify_archive.py', 'prepare_ci.py', 'source.lock.json'):
            add(output, f'{source_root}/{name}', (ROOT / name).read_bytes(), name.endswith('.py'))
        for path in sorted((ROOT / 'ports').rglob('*')):
            if path.is_file():
                add(output, f'{source_root}/ports/{path.relative_to(ROOT / "ports")}', path.read_bytes())
        for name, selected in lock['sources'].items():
            original = ROOT / '.downloads' / f'{name}.tar.gz'
            if digest(original) != selected['sha256']:
                raise ValueError(f'Upstream source archive changed: {name}')
            with tarfile.open(original) as source:
                for item in source.getmembers():
                    if item.isfile():
                        relative = '/'.join(item.name.split('/')[1:])
                        add(output, f'{source_root}/upstream/{name}/{relative}', source.extractfile(item).read(),
                            bool(item.mode & 0o111))
            add(output, f'{source_root}/upstream/{name}/.source-revision', (selected['revision'] + '\n').encode())
        # Include the exact local runtime port and its upstream OCaml sources.
        for path in sorted((tools / 'ocaml').rglob('*')):
            if (path.is_file() and not any(part.startswith('.') or part in ('dist', 'verification', '__pycache__', 'evidence', 'logs', 'plans')
                                           for part in path.relative_to(tools / 'ocaml').parts)):
                add(output, f'{source_root}/toolchain/ocaml/{path.relative_to(tools / "ocaml")}', path.read_bytes())
        upstream_ocaml = tools / 'ocaml/.toolchains/ocaml-4.14.2.tar.gz'
        add(output, f'{source_root}/toolchain/ocaml-4.14.2.tar.gz', upstream_ocaml.read_bytes())
    licenses = dist / 'licenses'
    licenses.mkdir(exist_ok=True)
    shutil.copy2(ROOT / 'upstream/cpdf-source/LICENSE.md', licenses / 'CPDF-LICENSE.md')
    shutil.copy2(ROOT / 'upstream/camlpdf/LICENSE', licenses / 'CamlPDF-LICENSE')
    shutil.copytree(tools / 'ocaml/dist/licenses', licenses / 'ocaml', dirs_exist_ok=True)
    shutil.copytree(tools / 'ocaml/licenses', licenses / 'llvm-wasi', dirs_exist_ok=True)
    shutil.copy2(tools / 'wasm-tools/dist/licenses/Wasmtime-LICENSE', licenses / 'Wasmtime-LICENSE')
    shutil.copy2(ROOT / 'README.md', dist / 'README.md')
    shutil.copy2(ROOT / 'run.py', dist / 'run.py')
    shutil.copy2(ROOT / 'source.lock.json', dist / 'source.lock.json')
    payload = [dist / name for name in ('cpdf.wasm', 'cpdf.component.wasm', 'README.md', 'run.py',
               'source.lock.json', 'wisp.toml', sources.name)]
    for directory in ('licenses', 'ocaml', 'wit', 'release'):
        payload += [path for path in sorted((dist / directory).rglob('*')) if path.is_file()
                    and not any(part in {'build', 'logs', 'evidence', 'verification', '__pycache__'} for part in path.relative_to(dist).parts)
                    and path.name not in {'build.json', 'verification.json'}
                    and not path.name.endswith(('.log', '.build.json'))]
    inventory = {str(path.relative_to(dist)): {'sha256': digest(path), 'bytes': path.stat().st_size}
                 for path in payload}
    metadata = {'schema': 1, 'name': 'coherentpdf:cpdf', 'version': version,
                'kind': 'wasi-command', 'license': 'AGPL-3.0-or-later',
                'entrypoint': 'cpdf.component.wasm', 'files': inventory}
    (dist / 'package.json').write_text(json.dumps(metadata, indent=2) + '\n')
    payload.append(dist / 'package.json')
    bundle = dist / f'cpdf-{version}.wasi.tar.gz'
    with archive(bundle) as output:
        for path in sorted(payload):
            add(output, f'cpdf-{version}/{path.relative_to(dist)}', path.read_bytes(), path.suffix == '.py')
    for path in (sources, bundle):
        Path(str(path) + '.sha256').write_text(f'{digest(path)}  {path.name}\n')
    print(json.dumps({'bundle': str(bundle), 'sha256': digest(bundle), 'bytes': bundle.stat().st_size,
                      'sourceArchive': str(sources)}, indent=2))


if __name__ == '__main__':
    main()
