#!/usr/bin/env python3
"""Explicit native bootstrap for JS compiler guests; application builds stay in Wasm."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from package_support import digest, environment, run, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT / 'out/javascript-toolchain-bootstrap')
    parser.add_argument('--offline', action='store_true')
    parser.add_argument('--go', default='go', help='native Go 1.27.2 bootstrap compiler')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    env = environment()
    tools = Path(env['WISP_BUILDTOOLS_ROOT'])
    javascript = tools / 'javascript'
    source = json.loads((HERE / 'source.json').read_text())
    report = {'schemaVersion': 1, 'name': 'javascript-toolchain-bootstrap',
              'status': 'blocked', 'nativeBootstrapOnly': True, 'commands': []}
    try:
        for relative, expected in source['bootstrapSourceSha256'].items():
            if digest(javascript / relative) != expected:
                raise ValueError(f'compiler bootstrap source changed: {relative}')
        version = subprocess.check_output(['rustc', '--version'], text=True, env=env).strip()
        if version != 'rustc 1.99.0 (b940084d7 2026-09-28)':
            raise ValueError('compiler guest bootstrap needs rustc 1.99.0; found ' + version)
        env['CARGO_TARGET_DIR'] = str(javascript / '.toolchains/cargo-target')
        command = ['cargo', 'build', '--manifest-path', javascript / 'tools/componentize-wasi/Cargo.toml',
                   '--release', '--locked', '--target', 'wasm32-wasip1', '-j', '2']
        if args.offline:
            command.append('--offline')
        run(command, out=out, label='bootstrap-componentizer', report=report, env=env, timeout=1800)
        shutil.copyfile(Path(env['CARGO_TARGET_DIR']) / 'wasm32-wasip1/release/wisp-javascript-componentize.wasm',
                        out / 'componentize.wasm')
        command = [sys.executable, javascript / 'tools/build-esbuild-wasi.py', '--go', args.go,
                   '--output', out / 'esbuild.wasm', '--receipt', out / 'esbuild-build.json']
        if args.offline:
            command.append('--offline')
        run(command, out=out, label='bootstrap-esbuild', report=report, env=env, timeout=1800)
        sys.path.insert(0, str(tools))
        import wasm_tools
        # This runs the shared Wasm validator, before replacing either guest.
        os.environ.update(env)
        for name, expected in source['compilerGuests'].items():
            path = out / name
            run(wasm_tools.command('validate', path), out=out, label='validate-' + name,
                report=report, env=env)
            if path.stat().st_size != expected['bytes'] or digest(path) != expected['sha256']:
                raise ValueError(f'{name} differs from the verified bootstrap artifact; inspect {path}')
        inventory = javascript / 'checksums/wasm-tools.json'
        document = json.loads(inventory.read_text())
        for name, expected in source['compilerGuests'].items():
            staged = javascript / '.toolchains/wasm' / (name + '.pending')
            shutil.copyfile(out / name, staged)
            staged.replace(staged.with_name(name))
            document['files']['.toolchains/wasm/' + name] = expected
        shutil.copyfile(out / 'esbuild-build.json', javascript / '.toolchains/esbuild-build.json')
        write_json(inventory, document)
        report['status'] = 'passed'
        report['compilerGuests'] = source['compilerGuests']
    except Exception as error:
        report['error'] = str(error)
        print(str(error), file=sys.stderr)
    write_json(out / 'report.json', report)
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
