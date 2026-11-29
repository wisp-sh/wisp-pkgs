#!/usr/bin/env python3
"""Select, build and prepare packages for isolated CI uploads."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build as builder
from package_support import digest
from verify_dist import check_archive

CATALOG = json.loads((ROOT / 'ci/packages.json').read_text())
if set(CATALOG) != set(builder.PACKAGES):
    raise ValueError('CI catalog must cover every recovered recipe')
VERSION = re.compile(r'[0-9a-z][0-9a-z._+-]{0,63}\Z')
# These package-build targets select Clang or LLVM at the pinned buildtools revision.
LLVM_TOOLCHAINS = {'clang', 'java', 'kotlin', 'nim', 'python', 'rust', 'zig'}


def source_version(name):
    if name not in CATALOG:
        raise ValueError('unknown package: ' + name)
    version = json.loads((ROOT / 'packages' / name / 'source.json').read_text())['version']
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError('invalid source version')
    return version


def select(event, requested='all', changed=None):
    if event.get('release'):
        tag = event['release']['tag_name']
        if tag.startswith('cpdf-v'):
            return []
        name, separator, version = tag.rpartition('-v')
        if not separator or name not in CATALOG or version != source_version(name):
            raise ValueError('release tag must match a recipe name and its pinned version')
        return [name]
    if requested != 'all':
        source_version(requested)
        return [requested]
    if changed is None:
        return list(CATALOG)
    shared = ('ci/', '.github/workflows/packages.yml', '.github/workflows/recipe.yml',
              'build.py', 'package_support.py', 'verify_dist.py', 'patches/')
    # Changes to shared build inputs can affect every recipe.
    if any(path.startswith(shared) for path in changed):
        return list(CATALOG)
    return [name for name in CATALOG if any(path.startswith(f'packages/{name}/') for path in changed)]


def prepare(name, output, destination, *, release_tag=None):
    version = source_version(name)
    if release_tag is not None and release_tag != f'{name}-v{version}':
        raise ValueError('release tag differs from the pinned recipe version')
    report, _ = builder.verified(output, name)
    if report['version'] != version:
        raise ValueError('built report version differs from the pinned recipe')
    if destination.exists():
        raise ValueError('use a fresh upload directory')
    # Packaging verifies every artifact and retains the report, recipes and notices.
    import tempfile
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        result = builder.bundle(output, name, Path(temporary))
        archive = Path(result['path'])
        checked = check_archive(archive)
        if checked['packageComplete'] is not True or checked['kind'] != 'verified-package':
            raise ValueError('only complete verified packages can be uploaded')
        if not 0 < archive.stat().st_size <= 256 * 1024 * 1024:
            raise ValueError('package ZIP exceeds the server upload limit')
        destination.mkdir(parents=True)
        target = destination / f'{name}-{version}.package.zip'
        shutil.copyfile(archive, target)
    manifest = {'schema': 1, 'package': name, 'version': version, 'files': [
        {'name': target.name, 'size': target.stat().st_size, 'sha256': digest(target)}]}
    (destination / 'package-downloads.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    choice = commands.add_parser('select')
    choice.add_argument('--package', default='all')
    choice.add_argument('--event', type=Path)
    choice.add_argument('--base')
    choice.add_argument('--head', default='HEAD')
    for command in ['build', 'prepare']:
        child = commands.add_parser(command)
        child.add_argument('--package', required=True, choices=CATALOG)
        child.add_argument('--out', type=Path, default=ROOT / 'out/ci')
        child.add_argument('--upload', type=Path, default=ROOT / '.ci/publish')
    args = parser.parse_args()
    if args.command == 'select':
        event = json.loads(args.event.read_text()) if args.event else {}
        changed = None
        if args.base and set(args.base) != {'0'}:
            changed = subprocess.check_output(['git', 'diff', '--name-only', args.base, args.head],
                                              cwd=ROOT, text=True).splitlines()
        names = select(event, args.package, changed)
        matrix = {'include': [{'package': name, **CATALOG[name]} for name in names]}
        if os.environ.get('GITHUB_OUTPUT'):
            llvm = [item for item in matrix['include'] if item['toolchain'] in LLVM_TOOLCHAINS]
            other = [item for item in matrix['include'] if item['toolchain'] not in LLVM_TOOLCHAINS]
            with Path(os.environ['GITHUB_OUTPUT']).open('a') as output:
                output.write('matrix=' + json.dumps(matrix) + '\n')
                output.write('other-matrix=' + json.dumps({'include': other}) + '\n')
                output.write('llvm-matrix=' + json.dumps({'include': llvm}) + '\n')
                output.write('has-llvm=' + str(bool(llvm)).lower() + '\n')
                output.write('has-other=' + str(bool(other)).lower() + '\n')
                output.write('has-packages=' + str(bool(names)).lower() + '\n')
        print(json.dumps(matrix))
        return
    name = args.package
    source_version(name)
    if args.command == 'build':
        subprocess.run([sys.executable, str(ROOT / 'build.py'), 'build', name,
                        '--out', str(args.out.resolve())], cwd=ROOT, check=True)
    tag = os.environ.get('GITHUB_REF', '').removeprefix('refs/tags/') if os.environ.get('GITHUB_EVENT_NAME') == 'release' else None
    print(json.dumps(prepare(name, args.out.resolve() / name, args.upload.resolve(), release_tag=tag)))


if __name__ == '__main__':
    main()
