#!/usr/bin/env python3
"""Install local QR/Zstandard archives and run Node/Rust consumers offline."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import time

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from package_support import artifact, digest, environment, write_json


def release(directory: Path, identity: str) -> dict:
    metadata = json.loads((directory / 'library-release.json').read_text())
    if metadata.get('kind') != 'component-library' or metadata.get('identity') != identity:
        raise ValueError(f'expected {identity} Component library at {directory}')
    for filename, checksum in [
        ('component.wasm', metadata['componentSha256']),
        ('node.tgz', metadata['packages']['node']['sha256']),
        ('rust.crate', metadata['packages']['rust']['sha256']),
    ]:
        if digest(directory / filename) != checksum:
            raise ValueError(f'release checksum mismatch: {directory / filename}')
    return metadata


def unpack_crate(archive: Path, destination: Path) -> Path:
    destination.mkdir(parents=True)
    with tarfile.open(archive) as opened:
        # Generated crates contain ordinary directories/files only.
        for entry in opened.getmembers():
            if not (entry.isfile() or entry.isdir()):
                raise ValueError(f'unexpected crate archive member: {entry.name}')
        opened.extractall(destination, filter='data')
    roots = list(destination.glob('*/Cargo.toml'))
    if len(roots) != 1:
        raise ValueError(f'expected one crate root in {archive}')
    return roots[0].parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--qrcode-release', type=Path, required=True)
    parser.add_argument('--zstd-release', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists():
        parser.error(f'output exists; choose a fresh directory: {out}')
    qr_directory = args.qrcode_release.resolve()
    zstd_directory = args.zstd_release.resolve()
    out.mkdir(parents=True)
    (out / 'logs').mkdir()
    report = {'schemaVersion': 1, 'status': 'blocked', 'registryPublished': False,
              'nativeConsumerCompilation': True, 'commands': [], 'blockers': []}

    def run(label: str, command: list[str], *, cwd=out, env=None) -> None:
        started = time.monotonic()
        log = out / 'logs' / f'{label}.log'
        with log.open('w') as stream:
            result = subprocess.run(command, cwd=cwd, env=env, stdout=stream,
                                    stderr=subprocess.STDOUT, timeout=1800)
        report['commands'].append({'argv': command, 'cwd': str(cwd),
                                   'returncode': result.returncode,
                                   'seconds': round(time.monotonic() - started, 3),
                                   'log': str(log.relative_to(out))})
        write_json(out / 'report.json', report)
        if result.returncode:
            raise RuntimeError(f'{label} failed; see {log}\n{log.read_text()[-4000:]}')
        print(f'{label}: passed', flush=True)

    try:
        qr = release(qr_directory, 'wisp:qrcodegen')
        zstd = release(zstd_directory, 'wisp:zstd')
        report['releases'] = {name: {'identity': metadata['identity'],
                                     'version': metadata['version'],
                                     'componentSha256': metadata['componentSha256'],
                                     'packages': metadata['packages']}
                              for name, metadata in [('qrcodegen', qr), ('zstd', zstd)]}
        env = environment()
        node = Path(env['WISP_NODE'])
        npm = node.parent.parent / 'lib/node_modules/npm/bin/npm-cli.js'
        if not node.is_file() or not npm.is_file():
            raise RuntimeError(f'Node/npm installation required at {node.parent.parent}')
        write_json(out / 'package.json', {
            'name': 'wisp-package-showcase', 'private': True, 'type': 'module',
            'dependencies': {
                qr['packages']['node']['name']: 'file:' + str(qr_directory / 'node.tgz'),
                zstd['packages']['node']['name']: 'file:' + str(zstd_directory / 'node.tgz'),
            },
        })
        # Keep npm cache and generated lockfiles in the chosen output directory.
        run('npm-install', [str(node), str(npm), 'install', '--offline', '--ignore-scripts',
                            '--no-audit', '--no-fund', '--cache', str(out / 'npm-cache')], env=env)
        shutil.copy2(HERE / 'demo.mjs', out / 'demo.mjs')
        run('node-prepare', [str(node), 'demo.mjs', 'prepare'], env=env)

        qr_crate = unpack_crate(qr_directory / 'rust.crate', out / 'installed-rust/qrcodegen')
        zstd_crate = unpack_crate(zstd_directory / 'rust.crate', out / 'installed-rust/zstd')
        consumer = out / 'rust-consumer'
        (consumer / 'src').mkdir(parents=True)
        shutil.copy2(HERE / 'main.rs', consumer / 'src/main.rs')
        (consumer / 'Cargo.toml').write_text(
            '[package]\nname = "wisp-package-showcase"\nversion = "0.1.0"\nedition = "2024"\n'
            '[workspace]\n[dependencies]\n'
            'qr = { package = ' + json.dumps(qr['packages']['rust']['name'])
            + ', path = ' + json.dumps(str(qr_crate)) + ' }\n'
            'zstd = { package = ' + json.dumps(zstd['packages']['rust']['name'])
            + ', path = ' + json.dumps(str(zstd_crate)) + ' }\n'
            '[profile.dev]\ndebug = 0\n')
        cargo = env.get('WISP_CONSUMER_CARGO', shutil.which('cargo'))
        if not cargo:
            raise RuntimeError('native Cargo is required to test the Rust consumer')
        cargo_env = {**env, 'CARGO_TARGET_DIR': os.environ.get(
            'WISP_SHOWCASE_CARGO_TARGET', str(ROOT / '.cache/showcase-cargo'))}
        run('cargo-lock', [cargo, 'generate-lockfile', '--offline'], cwd=consumer, env=cargo_env)
        run('cargo-build', [cargo, 'build', '--locked', '--offline', '-j2'], cwd=consumer, env=cargo_env)
        binary = Path(cargo_env['CARGO_TARGET_DIR']).resolve() / 'debug/wisp-package-showcase'
        run('rust-roundtrip', [str(binary)], env=cargo_env)
        run('node-verify', [str(node), 'demo.mjs', 'verify'], env=env)
        report.update(status='passed', checks={
            'localNpmArchivesInstalledOffline': True,
            'localRustArchivesBuiltOffline': True,
            'nodeCompressedFrameDecodedByRust': True,
            'rustCompressedFrameDecodedByNode': True,
            'nodeAndRustSvgBytesIdentical': True,
        })
        report['artifacts'] = [artifact(out, out / name) for name in (
            'example.svg', 'node.zst', 'rust.svg', 'rust.zst',
            'package-lock.json', 'rust-consumer/Cargo.lock')]
    except Exception as error:
        report['blockers'].append(str(error))
        print(error, file=sys.stderr)
    write_json(out / 'report.json', report)
    print(f'showcase: {report["status"]}; report: {out / "report.json"}')
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
