#!/usr/bin/env python3
"""Fetch checksum-pinned CPDF, CamlPDF and the WASI command adapter."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent


def fetch(selected: dict, destination: Path):
    if not destination.exists():
        with urllib.request.urlopen(selected['url']) as response, destination.open('wb') as output:
            shutil.copyfileobj(response, output)
    with destination.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != selected['sha256']:
        raise ValueError(f'Checksum mismatch: {destination}')


def main():
    lock = json.loads((ROOT / 'source.lock.json').read_text())
    downloads = ROOT / '.downloads'
    downloads.mkdir(exist_ok=True)
    upstream = ROOT / 'upstream'
    upstream.mkdir(exist_ok=True)
    for name, selected in lock['sources'].items():
        archive = downloads / f'{name}.tar.gz'
        fetch(selected, archive)
        if (upstream / name).exists():
            continue
        with tempfile.TemporaryDirectory(prefix='.source-', dir=upstream) as temporary:
            stage = Path(temporary)
            with tarfile.open(archive) as source:
                for member in source.getmembers():
                    member.name = '/'.join(member.name.split('/')[1:])
                    if member.name:
                        source.extract(member, stage, filter='data')
            (stage / '.source-revision').write_text(selected['revision'] + '\n')
            stage.rename(upstream / name)
    fetch(lock['commandAdapter'], downloads / 'wasi_snapshot_preview1.command.wasm')
    print('Pinned sources and adapter are available.')


if __name__ == '__main__':
    main()
