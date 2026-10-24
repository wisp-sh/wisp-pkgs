#!/usr/bin/env python3
"""Run the packaged CPDF Component with access to the current directory."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess

parser = argparse.ArgumentParser(description=__doc__, add_help=False)
parser.add_argument('--dir', action='append', default=[])
args, command = parser.parse_known_args()
if command[:1] == ['--']:
    command.pop(0)
host = (os.environ.get('WISP_WORKER') or shutil.which('wisp-worker')
        or os.environ.get('WISP_OCAML_WASMTIME') or os.environ.get('WISP_BOOTSTRAP_WASMTIME')
        or shutil.which('wasmtime'))
if not host:
    raise SystemExit('Install wisp-worker or set WISP_WORKER.')
root = Path(__file__).resolve().parent
component = root / 'cpdf.component.wasm'
if not component.exists():
    component = root / 'dist/cpdf.component.wasm'
mounts = ['--dir', f'{Path.cwd()}::/']
for directory in args.dir:
    mounts += ['--dir', directory]
raise SystemExit(subprocess.run([host, 'run', '-W', 'exceptions=y', *mounts, component, *command]).returncode)
