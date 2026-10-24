#!/usr/bin/env python3
"""Explicit native bootstrap for JS compiler guests; application builds stay in Wasm."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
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
        # Keep path remapping and verification identical to compiler CI.
        command = [sys.executable, javascript / 'bootstrap.py', '--rebuild', '--go', args.go]
        if args.offline:
            command.append('--offline')
        run(command, out=out, label='bootstrap-compilers', report=report, env=env, timeout=1800)
        sys.path.insert(0, str(tools))
        import wasm_tools
        # Retain verified copies without changing the compiler's locked inventory.
        os.environ.update(env)
        for name, expected in source['compilerGuests'].items():
            path = out / name
            shutil.copyfile(javascript / '.toolchains/wasm' / name, path)
            run(wasm_tools.command('validate', path), out=out, label='validate-' + name,
                report=report, env=env)
            if path.stat().st_size != expected['bytes'] or digest(path) != expected['sha256']:
                raise ValueError(f'{name} differs from the verified bootstrap artifact; inspect {path}')
        shutil.copyfile(javascript / '.toolchains/esbuild-build.json', out / 'esbuild-build.json')
        report['status'] = 'passed'
        report['compilerGuests'] = source['compilerGuests']
    except Exception as error:
        report['error'] = str(error)
        print(str(error), file=sys.stderr)
    write_json(out / 'report.json', report)
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
