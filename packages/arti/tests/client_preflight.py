#!/usr/bin/env python3
"""Compile a network dependency with the full locked client's selected features.

Uses the installed Wasm compiler and the already resolved full-client metadata.
This is a diagnostic build, not evidence of a working Tor client.
"""
import argparse
import fcntl
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from package_support import checkout_root
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--out', type=Path, required=True)
parser.add_argument('--metadata', type=Path, required=True)
parser.add_argument('--package', default='tokio')
args = parser.parse_args()
package = Path(__file__).resolve().parents[1]
memory_lock = Path(os.environ.get('WISP_COMPILER_MEMORY_LOCK', package.parent.parent / '.cache/compiler-memory.lock'))
memory_lock.parent.mkdir(parents=True, exist_ok=True)
lock_stream = memory_lock.open('a')
fcntl.flock(lock_stream, fcntl.LOCK_EX)
tools = Path(os.environ.get('WISP_BUILDTOOLS_ROOT', checkout_root('wisp-buildtools','vise-buildtools')))
runner_path = Path(os.environ.get('WISP_RUST', tools / 'rust/dist/compiler')) / 'scripts/runner.py'
spec = importlib.util.spec_from_file_location('runner', runner_path)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)
out = args.out.resolve()
build = runner.Builder(SimpleNamespace(manifest_path=package / 'client/Cargo.toml', out_dir=out,
    wasmtime=os.environ.get('WISP_RUST_WASMTIME', str(checkout_root('wisp','vise')/'.tools/shared-hosts/vise-wasmtime-49.0.1/wasmtime')),
    target='wasm32-wasip3', report=out / 'report.json', cargo='cargo',
    vendor_dir=package / 'cache/client-verified-vendor', timeout=1800, crate_type='rlib',
    cfg=['tokio_unstable']))
metadata = json.loads(args.metadata.read_text())
build.source_snapshot(metadata)
build.packages = {p['id']: p for p in metadata['packages']}
build.nodes = {p['id']: p for p in metadata['resolve']['nodes']}
build.root_id = metadata['resolve']['root']
if build.packages[build.root_id]['manifest_path'] != str(package / 'client/Cargo.toml'):
    raise RuntimeError('metadata is not from the full-client manifest')
build.configure_units()
build.report['scope'] = f'Full-client graph diagnostic: {args.package}, with active upstream features'
build.report['metadataSha256'] = runner.sha256(args.metadata)
runner.json_write(out / 'report.json', build.report)
try:
    target, = [p for p in build.packages.values() if p['name'] == args.package
               and (p['id'], 'runtime') in build.unit_features]
    artifact = build.compile_library(target['id'])
    build.report['artifact'] = {'path': str(artifact), 'sha256': runner.sha256(artifact)}
except (runner.BuildError, OSError, ValueError) as error:
    build.report['failure'] = str(error)
    print(error, file=sys.stderr)
    sys.exit(2)
finally:
    runner.json_write(out / 'report.json', build.report)
