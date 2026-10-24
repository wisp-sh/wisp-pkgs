#!/usr/bin/env python3
"""Check distributed bytes against package reports and write an artifact index."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import zipfile

from package_support import digest, write_json


def check_archive(path: Path) -> dict:
    checksum = digest(path)
    expected = checksum + '  ' + path.name
    if path.with_suffix('.zip.sha256').read_text().strip() != expected:
        raise ValueError(f'archive checksum sidecar mismatch: {path}')
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError(f'duplicate ZIP entry: {path}')
        for name in names:
            relative = PurePosixPath(name)
            if relative.is_absolute() or '..' in relative.parts or '\\' in name:
                raise ValueError(f'unsafe ZIP entry: {name}')
        bad = archive.testzip()
        if bad is not None:
            raise ValueError(f'ZIP CRC mismatch: {bad}')
        report = json.loads(archive.read('report.json'))
        metadata = json.loads(archive.read('bundle.json'))
        if report['schemaVersion'] != 1 or metadata['schemaVersion'] != 1:
            raise ValueError(f'unsupported report or bundle schema: {path}')
        if any(metadata[key] != report[key] for key in ('name', 'version')):
            raise ValueError(f'bundle identity differs from report: {path}')
        if metadata['reportStatus'] != report['status']:
            raise ValueError(f'bundle status differs from report: {path}')
        complete = report['status'] == 'passed'
        if report['status'] not in ('passed', 'blocked') or metadata['packageComplete'] is not complete:
            raise ValueError(f'inconsistent completion status: {path}')
        allowed_kinds = ('verified-package',) if complete else ('compatibility-milestone', 'blocked-build-attempt')
        if metadata['kind'] not in allowed_kinds:
            raise ValueError(f'inconsistent bundle kind: {path}')
        tests = report.get('tests', [])
        if complete and (not tests or any(item.get('passed') is not True for item in tests)):
            raise ValueError(f'missing or failing package tests: {path}')
        if metadata['kind'] == 'compatibility-milestone' and not any(item.get('passed') is True for item in tests):
            raise ValueError(f'compatibility bundle lacks a successful check: {path}')
        if metadata['kind'] == 'blocked-build-attempt' and not report.get('blockers'):
            raise ValueError(f'blocked build attempt lacks failure evidence: {path}')
        artifacts = report['artifacts']
        if not artifacts:
            raise ValueError(f'empty artifact report: {path}')
        seen = set()
        for item in artifacts:
            name = item['path']
            if name in seen:
                raise ValueError(f'duplicate reported artifact: {name}')
            seen.add(name)
            with archive.open(name) as stream:
                actual = hashlib.file_digest(stream, 'sha256').hexdigest()
            if actual != item['sha256']:
                raise ValueError(f'packaged artifact checksum mismatch: {name}')
            if 'bytes' in item and archive.getinfo(name).file_size != item['bytes']:
                raise ValueError(f'packaged artifact size mismatch: {name}')
        result = {key: report[key] for key in ('name', 'version', 'status')}
        result.update(packageComplete=complete, sha256=checksum, bytes=path.stat().st_size,
                      kind=metadata['kind'],
                      verifiedArtifacts=len(artifacts), reportTestGroups=len(tests),
                      archiveIntegrity='passed')
        for key in ('scope', 'limitations', 'blockers', 'toolchain', 'milestones'):
            if key in report:
                result[key] = report[key]
        return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', nargs='+', type=Path)
    parser.add_argument('--index', required=True, type=Path)
    args = parser.parse_args()
    packages = []
    for path in args.archives:
        result = check_archive(path)
        result['archive'] = Path(os.path.relpath(path.resolve(), args.index.parent.resolve())).as_posix()
        packages.append(result)
        print(f"{result['name']}: {result['status']}; {result['verifiedArtifacts']} artifact hashes verified")
    write_json(args.index, {'schemaVersion': 1,
                           'allProjectsComplete': all(item['packageComplete'] for item in packages),
                           'registryPublished': False,
                           'archiveChecks': ['ZIP CRC', 'SHA-256 sidecar', 'Reported artifact hashes and sizes',
                                             'Report identity, tests, and completion status'],
                           'packages': packages})


if __name__ == '__main__':
    main()
