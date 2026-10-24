#!/usr/bin/env python3
"""Cross-check guest frames with an independently installed native zstd CLI."""
import hashlib
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys


def main():
    mode, output = sys.argv[1], Path(sys.argv[2])
    directory = output / 'interop'
    tool = shutil.which('zstd')
    if not tool:
        raise RuntimeError('native zstd CLI is required only for interoperability tests')
    if mode == 'prepare':
        directory.mkdir(exist_ok=True)
        data = [
            ('empty', b''),
            ('all-bytes', bytes(range(256)) * 8),
            ('unicode', ('Hello, 世界! Καλημέρα 🌍\0' * 30).encode()),
            ('random', random.Random(12345).randbytes(65536)),
            ('repeated', b'Wisp binary compression\0' * 8192),
        ]
        fixtures = []
        for name, payload in data:
            raw = directory / (name + '.bin')
            raw.write_bytes(payload)
            for known_size in (True, False):
                frame = name + ('-known.zst' if known_size else '-unknown.zst')
                command = [tool, '-q', '-c', '-3', '--check',
                           '--content-size' if known_size else '--no-content-size', str(raw)]
                result = subprocess.run(command, check=True, capture_output=True)
                (directory / frame).write_bytes(result.stdout)
                fixtures.append(dict(name=name + ('-known' if known_size else '-unknown'),
                                     raw=raw.name, frame=frame, bytes=len(payload),
                                     sha256=hashlib.sha256(payload).hexdigest(), knownSize=known_size))
        version = subprocess.run([tool, '--version'], check=True, capture_output=True, text=True).stdout.strip()
        (directory / 'fixtures.json').write_text(json.dumps(dict(fixtures=fixtures, hostVersion=version), indent=2) + '\n')
        print(json.dumps(dict(passed=True, hostVersion=version, fixtures=len(fixtures))))
    elif mode == 'verify':
        metadata = json.loads((directory / 'fixtures.json').read_text())
        for fixture in metadata['fixtures']:
            frame = directory / ('guest-' + fixture['name'] + '.zst')
            decoded = subprocess.run([tool, '-q', '-d', '-c', str(frame)], check=True, capture_output=True).stdout
            if decoded != (directory / fixture['raw']).read_bytes():
                raise AssertionError('native decoder mismatch: ' + fixture['name'])
        print(json.dumps(dict(passed=True, guestFramesDecoded=len(metadata['fixtures']),
                              hostVersion=metadata['hostVersion'])))
    else:
        raise ValueError('expected prepare or verify')


if __name__ == '__main__':
    main()
