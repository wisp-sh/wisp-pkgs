#!/usr/bin/env python3
"""Build real projects with Wasm-hosted compilers and bundle verified outputs."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import zipfile

from package_support import ROOT, digest, environment, write_json

PACKAGES = ('arti', 'sqlite', 'pugixml', 'gojq', 'markdown-it',
            'zig-clap', 'jsony', 'as-bignum', 'swift-collections', 'jsoup',
            'kotlinx-collections-immutable', 'python-markdown', 'grain-toml', 'yaml', 'ts-rust',
            'qrcodegen', 'zstd')



# These records remain in local build output or private development storage.
_PRIVATE_DIRECTORIES = {'evidence', 'compiler-evidence', 'final-evidence', 'logs',
    'compiler-logs', 'native-guards', 'consumers', 'interop', 'compiler',
    'build-scripts', 'cli-project', 'socks-build', 'client-build',
    'client-network-preflight', 'rust-guest', 'classes', 'target', 'build'}
_PRIVATE_FILES = {'compiler-receipt.json', 'compiler-bootstrap.json', 'compiler-manifest.json',
    'compiler-changes.json', 'integration-notes.json', 'backend.json', 'build-inputs.json',
    'hosted-build.json', 'swift-module-build.json', 'recipe-inputs.json', 'cargo-metadata.json',
    'cli-receipt.json', 'feature-probe-receipt.json', 'node-observations.json',
    'wasmtime-observations.json', 'source-snapshot.json', 'notice-inputs.json',
    'rust-library-inputs.json', 'jvm-heap-derivation.json', 'report.json', 'resources.json',
    'PLAN.md', 'STATUS.md', 'SETUP-STATUS.md', 'PACK-STATUS.md'}


def public_artifact(name: str) -> bool:
    path = PurePosixPath(name)
    # Upstream source and licensing payloads retain their original layout.
    if path.parts and path.parts[0] in {'source', 'sources', 'licenses', 'notices', 'license-inputs'}:
        return True
    return (not any(part in _PRIVATE_DIRECTORIES for part in path.parts)
            and path.name not in _PRIVATE_FILES
            and not path.name.startswith(('resources-', 'native-guard'))
            and not path.name.endswith(('.log', '.jsonl', '.stdout', '.stderr', '.time',
                                        '.build.json', '.dwo', '.dwp', '.pdb')))


def distribution_report(report: dict, artifacts: list[dict]) -> dict:
    summary = {key: report[key] for key in ('schemaVersion', 'name', 'version', 'status')}
    summary['tests'] = [{'name': test['name'], 'passed': test.get('passed') is True}
                        for test in report.get('tests', [])]
    summary['artifacts'] = artifacts
    for key in ('scope', 'limitations', 'componentModel', 'wispLibraryPackaged', 'fullyWasmHostedBuild'):
        if key in report:
            summary[key] = report[key]
    if report.get('status') == 'blocked':
        summary['blockers'] = ['Build incomplete; inspect the local build report for diagnostics.']
    return summary


def recipe_files(directory: Path):
    ignored = {'cache', 'build', 'out', 'dist', '__pycache__', 'node_modules', *_PRIVATE_DIRECTORIES}
    for current, directories, files in os.walk(directory, followlinks=False):
        directories[:] = sorted(name for name in directories
                                if name not in ignored and not name.startswith('.')
                                and not (Path(current) / name).is_symlink())
        for name in sorted(files):
            path = Path(current) / name
            if not name.startswith('.') and path.is_file() and not path.is_symlink() and (public_artifact(path.relative_to(directory).as_posix()) or name in {'compiler-bootstrap.json', 'compiler-compatibility.json'}):
                yield path


def selected(names: list[str]) -> list[str]:
    if not names or names == ['all']:
        return list(PACKAGES)
    if 'all' in names or any(name not in PACKAGES for name in names):
        raise ValueError('choose all or package names: ' + ', '.join(PACKAGES))
    return list(dict.fromkeys(names))


def checked_artifacts(directory: Path, report: dict) -> list[Path]:
    directory = directory.resolve()
    entries = report.get('artifacts')
    if not isinstance(entries, list) or not entries:
        raise ValueError('report contains no artifacts')
    paths, seen = [], set()
    for item in entries:
        name = item['path']
        relative = PurePosixPath(name)
        if not name or relative.is_absolute() or '..' in relative.parts or '\\' in name:
            raise ValueError(f'unsafe artifact path: {name}')
        if name in seen:
            raise ValueError(f'duplicate artifact path: {name}')
        seen.add(name)
        path = directory / name
        if any(parent.is_symlink() for parent in (path, *path.parents) if parent != directory.parent):
            raise ValueError(f'symlink in artifact path: {name}')
        if not path.resolve().is_relative_to(directory) or not path.is_file():
            raise ValueError(f'missing or escaping artifact: {name}')
        if digest(path) != item['sha256']:
            raise ValueError(f'artifact checksum mismatch: {name}')
        paths.append(path)
    return paths


def verified(directory: Path, name: str) -> tuple[dict, list[Path]]:
    report = json.loads((directory / 'report.json').read_text())
    if report.get('schemaVersion') != 1 or report.get('name') != name:
        raise ValueError('package report identity/schema mismatch')
    if report.get('status') != 'passed':
        raise ValueError('package is ' + str(report.get('status')) + ': ' + json.dumps(report.get('blockers', [])))
    tests = report.get('tests', [])
    if not tests or any(test.get('passed') is not True for test in tests):
        raise ValueError('package has missing or failing tests')
    return report, checked_artifacts(directory, report)


def bundle(directory: Path, name: str, dist: Path, *, recipes: Path = ROOT / 'packages',
           compatibility: bool = False, blocked_attempt: bool = False) -> dict:
    directory = directory.resolve()
    if compatibility and blocked_attempt:
        raise ValueError('choose compatibility milestone or blocked build attempt')
    incomplete = compatibility or blocked_attempt
    if incomplete:
        report = json.loads((directory / 'report.json').read_text())
        if report.get('schemaVersion') != 1 or report.get('name') != name or report.get('status') != 'blocked':
            raise ValueError('incomplete bundles require a blocked package report with matching identity')
        if compatibility and not any(test.get('passed') is True for test in report.get('tests', [])):
            raise ValueError('compatibility bundle requires a successful runtime milestone')
        if blocked_attempt and not report.get('blockers'):
            raise ValueError('blocked build attempt requires recorded failure evidence')
        artifacts = checked_artifacts(directory, report)
    else:
        report, artifacts = verified(directory, name)
    version = str(report['version'])
    if not version or any(character not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._+-' for character in version):
        raise ValueError('invalid package version')
    dist.mkdir(parents=True, exist_ok=True)
    suffix = '-compatibility' if compatibility else '-blocked' if blocked_attempt else ''
    target = dist / f'{name}-{version}{suffix}.zip'
    if target.exists():
        raise ValueError(f'archive exists; choose a fresh dist directory: {target}')
    public_paths = [path for path in artifacts if public_artifact(path.relative_to(directory).as_posix())]
    if not public_paths:
        raise ValueError('package contains no distributable artifacts')
    payloads = {path.relative_to(directory).as_posix(): path.read_bytes() for path in public_paths}
    manifest = [{'path': path.relative_to(directory).as_posix(), 'sha256': digest(path),
                 'bytes': path.stat().st_size} for path in public_paths]
    payloads['report.json'] = (json.dumps(distribution_report(report, manifest), indent=2) + '\n').encode()
    recipe_payloads = {}
    for path in recipe_files(recipes / name):
        key = 'recipe/packages/' + name + '/' + path.relative_to(recipes / name).as_posix()
        recipe_payloads[key] = path.read_bytes()
    recipe_payloads['recipe/package_support.py'] = (ROOT / 'package_support.py').read_bytes()
    recipe_payloads['recipe/build.py'] = (ROOT / 'build.py').read_bytes()
    recipe_payloads['recipe/verify_dist.py'] = (ROOT / 'verify_dist.py').read_bytes()
    recipe_payloads['recipe/README.md'] = (ROOT / 'README.md').read_bytes()
    for path in sorted((ROOT / 'patches').glob('*.patch')):
        recipe_payloads['recipe/patches/' + path.name] = path.read_bytes()
    # A package may already ship a standalone recipe, including its offline
    # archives. Keep distributable artifacts at their original path and hash.
    prefix = 'packaging-recipe' if any(key in payloads and payloads[key] != value
                                      for key, value in recipe_payloads.items()) else 'recipe'
    for key, value in recipe_payloads.items():
        payloads[prefix + key[len('recipe'):]] = value
    payloads['bundle.json'] = (json.dumps({'schemaVersion': 1, 'name': name, 'version': version,
        'kind': 'compatibility-milestone' if compatibility else 'blocked-build-attempt' if blocked_attempt else 'verified-package',
        'packageComplete': not incomplete, 'reportStatus': report['status'],
        'sourceRecipeDirectory': prefix}, indent=2) + '\n').encode()
    with tempfile.NamedTemporaryFile(prefix='.' + target.name + '.', suffix='.pending',
                                     dir=dist, delete=False) as stream:
        temporary = Path(stream.name)
    try:
        with temporary.open('wb') as stream:
            with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
                for name_in_archive, payload in sorted(payloads.items()):
                    info = zipfile.ZipInfo(name_in_archive, date_time=(1980, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.external_attr = 0o100644 << 16
                    archive.writestr(info, payload, compresslevel=9)
        os.link(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    result = {'name': name, 'version': version, 'path': str(target),
              'sha256': digest(target), 'bytes': target.stat().st_size}
    target.with_suffix('.zip.sha256').write_text(result['sha256'] + '  ' + target.name + '\n')
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('list', 'build', 'verify', 'package', 'package-compatibility', 'package-attempt', 'status'))
    parser.add_argument('names', nargs='*')
    parser.add_argument('--out', type=Path, default=ROOT / 'out')
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--offline', action='store_true', help='require cached upstream sources')
    args = parser.parse_args()
    names = selected(args.names)
    if args.command == 'list':
        print('\n'.join(names))
        return 0
    root = args.out.resolve()
    results = []
    for name in names:
        directory = root / name
        result = {'name': name, 'status': 'blocked'}
        try:
            if args.command == 'build':
                if directory.exists():
                    raise ValueError(f'output exists; use a fresh --out directory: {directory}')
                root.mkdir(parents=True, exist_ok=True)
                command = [sys.executable, ROOT / 'packages' / name / 'build.py', '--out', directory]
                if args.offline:
                    command.append('--offline')
                print(f'Building {name}', flush=True)
                completed = subprocess.run([str(part) for part in command], env=environment(), cwd=ROOT)
                if completed.returncode:
                    raise ValueError(f'build exited {completed.returncode}; see {directory}/report.json')
            if args.command == 'status':
                report = json.loads((directory / 'report.json').read_text())
                result.update(status=report.get('status'), blockers=report.get('blockers', []),
                              artifacts=len(report.get('artifacts', [])))
            elif args.command == 'package-compatibility':
                result.update(status='compatibility', archive=bundle(directory, name, args.dist.resolve(), compatibility=True))
            elif args.command == 'package-attempt':
                result.update(status='blocked-attempt', archive=bundle(directory, name, args.dist.resolve(), blocked_attempt=True))
            else:
                report, artifacts = verified(directory, name)
                result.update(status='passed', version=report['version'], artifacts=len(artifacts),
                              tests=len(report['tests']))
                if args.command == 'package':
                    result['archive'] = bundle(directory, name, args.dist.resolve())
        except (OSError, ValueError, KeyError, TypeError) as error:
            result['status'] = 'blocked'
            result['error'] = str(error)
        results.append(result)
        print(json.dumps(result, ensure_ascii=False), flush=True)
    root.mkdir(parents=True, exist_ok=True)
    write_json(root / f'{args.command}-summary.json', {'schemaVersion': 1, 'packages': results})
    success = 'compatibility' if args.command == 'package-compatibility' else 'blocked-attempt' if args.command == 'package-attempt' else 'passed'
    return 0 if all(item['status'] == success for item in results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
