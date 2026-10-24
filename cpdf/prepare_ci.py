#!/usr/bin/env python3
"""Prepare only the verified command and corresponding source archives for CI."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent


def prepare(output):
    from verify_archive import verify
    metadata = verify()
    version = metadata['version']
    output.mkdir(parents=True, exist_ok=False)
    files = []
    # Publish corresponding sources before making the runnable bundle visible.
    for kind in ('sources', 'wasi'):
        name = f'cpdf-{version}.{kind}.tar.gz'
        path = ROOT / 'dist' / name
        data = path.read_bytes()
        if kind == 'sources' and hashlib.sha256(data).hexdigest() != metadata['sourceArchiveSha256']:
            raise ValueError('Corresponding source archive differs from the verified distribution.')
        files.append({'name': name, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()})
        shutil.copyfile(path, output / name)
    manifest = {'schema': 1, 'package': 'cpdf', 'version': version, 'files': files}
    (output / 'package-downloads.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    print(json.dumps(prepare(parser.parse_args().out), indent=2))
