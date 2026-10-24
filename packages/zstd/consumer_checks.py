#!/usr/bin/env python3
"""Install packaged npm/Rust archives and execute ordinary consumers offline."""
from __future__ import annotations
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from package_support import environment, run, write_json


def main():
    out = Path(sys.argv[1]).resolve()
    work = out / 'consumers'
    if work.exists(): shutil.rmtree(work)
    work.mkdir()
    env = environment()
    report = dict(status='blocked', commands=[], nativeConsumerCompilation=True,
                  registryPublished=False)
    def execute(label, command, **kwargs):
        try:
            return run(command, out=work, label=label, report=report, env=env,
                       timeout=1800, **kwargs)
        except subprocess.TimeoutExpired as error:
            log = work / 'logs' / (label + '.log')
            log.parent.mkdir(exist_ok=True)
            def text(value):
                return value.decode(errors='replace') if isinstance(value, bytes) else (value or '')
            log.write_text(text(error.stdout) + text(error.stderr))
            report['commands'].append({'argv': [str(arg) for arg in command], 'timedOut': True,
                'timeoutSeconds': 1800, 'log': str(log.relative_to(work))})
            report['blockers'] = [str(error)]
            write_json(work / 'report.json', report)
            raise
    node = Path(env['WISP_NODE'])
    npm = node.parent.parent / 'lib/node_modules/npm/bin/npm-cli.js'
    write_json(work / 'package.json', {'private': True, 'type': 'module',
               'dependencies': {'@wisp/zstd': 'file:' + str(out / 'library/node.tgz')}})
    execute('npm-install', [node, npm, 'install', '--offline', '--ignore-scripts',
            '--no-audit', '--no-fund', '--cache', work / 'npm-cache'], cwd=work)
    node_checks = execute('installed-node', [node, HERE / 'smoke.mjs',
        work / 'node_modules/@wisp/zstd/index.js', out / 'interop'])
    if not json.loads(node_checks.stdout)['passed']:
        raise RuntimeError('installed Node consumer failed')
    extracted = work / 'crates'
    extracted.mkdir()
    with tarfile.open(out / 'library/rust.crate') as opened:
        if any(not (m.isfile() or m.isdir()) for m in opened.getmembers()):
            raise ValueError('unexpected Rust archive member')
        opened.extractall(extracted, filter='data')
    manifests = list(extracted.glob('*/Cargo.toml'))
    if len(manifests) != 1:
        raise ValueError('expected one Rust crate')
    rust = work / 'rust'
    (rust / 'src').mkdir(parents=True)
    shutil.copyfile(HERE / 'consumer.rs', rust / 'src/main.rs')
    (rust / 'Cargo.toml').write_text('[package]\nname="zstd-package-consumer"\nversion="0.1.0"\n'
        'edition="2024"\n[workspace]\n[dependencies]\nzstd={package="wisp-wisp--zstd",path='
        + json.dumps(str(manifests[0].parent)) + '}\n[profile.dev]\ndebug=0\n')
    target = Path(env.get('WISP_ZSTD_CONSUMER_TARGET', ROOT / '.cache/zstd-consumer-target')).resolve()
    env['CARGO_TARGET_DIR'] = str(target)
    cargo = env.get('WISP_CONSUMER_CARGO', shutil.which('cargo'))
    if not cargo:
        raise RuntimeError('native Cargo required for Rust consumer verification')
    execute('cargo-lock', [cargo, 'generate-lockfile', '--offline'], cwd=rust)
    execute('cargo-build', [cargo, 'build', '--locked', '--offline', '-j1'], cwd=rust)
    execute('rust-consumer', [target / 'debug/zstd-package-consumer', out / 'interop'])
    execute('decode-rust-frame', ['zstd', '-q', '-d', '-f', out / 'interop/rust-encoded.zst',
                                 '-o', out / 'interop/rust-decoded.bin'])
    if (out / 'interop/rust-decoded.bin').read_bytes() != (out / 'interop/all-bytes.bin').read_bytes():
        raise AssertionError('native zstd failed to decode the Rust consumer frame')
    report['status'] = 'passed'
    write_json(work / 'report.json', report)
    print(json.dumps({'passed': True, 'installedNode': True, 'nativeRust': True,
                      'rustTypedErrorRecovery': True}))


if __name__ == '__main__':
    main()
