#!/usr/bin/env python3
"""Verify the final CPDF archive inventory and optionally execute its launcher."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent


def verify(run=False):
    version = json.loads((ROOT / 'source.lock.json').read_text())['version']
    bundle = ROOT / 'dist' / f'cpdf-{version}.wasi.tar.gz'
    expected_hash = Path(str(bundle) + '.sha256').read_text().split()[0]
    if hashlib.sha256(bundle.read_bytes()).hexdigest() != expected_hash:
        raise ValueError('Distribution archive checksum mismatch.')
    files = {}
    with tarfile.open(bundle, 'r:gz') as archive:
        total = 0
        for item in archive:
            parts = PurePosixPath(item.name).parts
            if (not item.isfile() or not parts or parts[0] != f'cpdf-{version}'
                    or any(part in ('', '.', '..') for part in item.name.split('/'))
                    or '\\' in item.name or item.name in files):
                raise ValueError('Unsafe or duplicate distribution archive member.')
            total += item.size
            if total > 256 * 1024 * 1024 or len(files) >= 20000:
                raise ValueError('Distribution archive exceeds verification limits.')
            files[item.name] = archive.extractfile(item).read()
    prefix = f'cpdf-{version}/'
    metadata = json.loads(files[prefix + 'package.json'])
    if metadata['name'] != 'coherentpdf:cpdf' or metadata['version'] != version or metadata['kind'] != 'wasi-command':
        raise ValueError('Distribution package identity mismatch.')
    if set(files) != {prefix + name for name in metadata['files']} | {prefix + 'package.json'}:
        raise ValueError('Distribution inventory differs from archive members.')
    for name, item in metadata['files'].items():
        data = files[prefix + name]
        if len(data) != item['bytes'] or hashlib.sha256(data).hexdigest() != item['sha256']:
            raise ValueError(f'Distribution file changed: {name}')
    for required in ['cpdf.component.wasm', 'run.py', f'cpdf-{version}.sources.tar.gz', 'licenses/CPDF-LICENSE.md', 'licenses/CamlPDF-LICENSE']:
        if prefix + required not in files:
            raise ValueError(f'Distribution is missing {required}')
    if run:
        with tempfile.TemporaryDirectory(prefix='cpdf-archive-') as directory:
            work = Path(directory)
            for name, data in files.items():
                path = work / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            launcher = work / prefix / 'run.py'
            subprocess.run([sys.executable, launcher, '-create-pdf', '-create-pdf-pages', '3', '-o', '/test.pdf'], cwd=work, check=True)
            result = subprocess.check_output([sys.executable, launcher, '-pages', '/test.pdf'], cwd=work, text=True)
            if result.strip() != '3':
                raise ValueError('Installed archive launcher returned the wrong page count.')
    return {'name': metadata['name'], 'version': version, 'verifiedFiles': len(metadata['files']), 'executed': run,
            'sourceArchiveSha256': metadata['files'][f'cpdf-{version}.sources.tar.gz']['sha256']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    print(json.dumps(verify(parser.parse_args().run), indent=2))
