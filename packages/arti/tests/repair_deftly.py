#!/usr/bin/env python3
"""Repair the known interrupted local SOCKS checkpoint after the crate-name patch.

This migration checks the exact affected compilation units and proves that the
old macro was never successfully invoked. It preserves other completed units.
Runs the two affected compiler commands in Wasm, then resumes the regular runner.
All heavy compilation is protected by the shared compiler-memory lock.
"""
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

package = Path(__file__).resolve().parents[1]
workspace = package.parent.parent
out = workspace / 'build/arti'
build = out / 'socks-build'
lock = workspace / '.cache/compiler-memory.lock'
lock.parent.mkdir(parents=True, exist_ok=True)
lock_stream = lock.open('a')
fcntl.flock(lock_stream, fcntl.LOCK_EX)
spec = importlib.util.spec_from_file_location('recipe', package / 'build.py')
recipe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recipe)
sha = recipe.digest
report_path = build / 'report.json'
report = json.loads(report_path.read_text())
assert len(report['executions']) == 84 and report['executions'][-1]['exitCode'] != 0
assert not any(p['package'] == 'derive-deftly-macros' for p in report['proceduralMacros'])
metadata = json.loads((build / 'metadata.json').read_text())
active = {u['package'] for u in report['compilationUnits']}
callers = []
for p in metadata['packages']:
    if p['name'] in active:
        for d in p['dependencies']:
            if d['name'] == 'derive-deftly':
                assert d.get('rename') is None
                callers.append(p['name'])
assert sorted(callers) == ['tor-bytes', 'tor-socksproto']
evidence = package / 'evidence'
old = evidence / 'socks-before-deftly-patch.json'
shutil.copyfile(report_path, old)
recipe.vendor('socks', True)
state_path = build / 'resume-state.json'
state = json.loads(state_path.read_text())
changes = []
for path, previous in state['sources'].items():
    current = sha(path)
    if current != previous:
        assert path.endswith('/derive-deftly-macros-1.12.1/.cargo-checksum.json')
        changes.append({'path': path, 'oldSha256': previous, 'newSha256': current})
        state['sources'][path] = current
assert len(changes) == 1
# Transitive compiler dependencies identify precisely the affected units.
changed_outputs = set()
affected = []
for index, record in enumerate(report['executions'][:-1]):
    if record['kind'] != 'compiler':
        continue
    argv = record['argv']
    depends = any('=' in arg and arg.split('=', 1)[1] in changed_outputs for arg in argv)
    original = any(arg.endswith('/derive-deftly-macros-1.12.1/macros.rs') for arg in argv)
    if original or depends:
        affected.append(index)
        changed_outputs.add(argv[argv.index('-o') + 1])
assert affected == [36, 38], affected
migrations = []
for index in affected:
    record = report['executions'][index]
    argv = record['argv']
    trace = build / 'macro-traces' / f'{index:03}.jsonl'
    for stream in ('stdout', 'stderr'):
        old_log = build / 'logs' / f'{index:03}-compiler.{stream}'
        shutil.copyfile(old_log, evidence / f'deftly-old-{index:03}.{stream}')
    if trace.exists():
        shutil.copyfile(trace, evidence / f'deftly-old-{index:03}.jsonl')
        trace.unlink()
    with (build / 'logs' / f'{index:03}-compiler.stdout').open('w') as stdout, \
         (build / 'logs' / f'{index:03}-compiler.stderr').open('w') as stderr:
        process = subprocess.run(argv, cwd=record['cwd'], stdout=stdout, stderr=stderr, timeout=1800)
    if process.returncode:
        raise RuntimeError(f'repair compiler {index} failed with {process.returncode}; checkpoint not advanced')
    output = Path(argv[argv.index('-o') + 1])
    migrations.append({'execution': index, 'argv': argv, 'oldOutputSha256': record['outputSha256'],
                       'newOutputSha256': sha(output), 'exitCode': process.returncode})
    record['outputSha256'] = sha(output)
    for stream in ('stdout', 'stderr'):
        record[stream + 'Sha256'] = sha(build / 'logs' / f'{index:03}-compiler.{stream}')
    for artifact in report.get('macroArtifacts', []):
        if artifact['program'] == str(output):
            artifact['sha256'] = sha(output)
# Replay reconstructs and verifies macro invocation receipts from the fresh traces.
report['executions'].pop()
recipe.write(report_path, report)
recipe.write(state_path, state)
recipe.write(evidence / 'deftly-checkpoint-migration.json', {
    'reason': 'Replace Cargo manifest introspection with the pinned dependency alias; no prior invocation of this macro succeeded.',
    'callers': callers, 'rebuiltExecutions': migrations, 'retainedExecutions': 81,
    'discardedFailedExecutions': 1, 'sourceChanges': changes,
    'previousReceipt': old.name, 'previousReceiptSha256': sha(old)})
runner = Path('/home/luap/vise-buildtools/rust/dist/compiler/scripts/runner.py')
command = [sys.executable, '-I', str(runner), 'build', '--manifest-path', str(package / 'socks/Cargo.toml'),
    '--out-dir', str(build), '--offline', '--vendor-dir', str(package / 'cache/socks-verified-vendor'),
    '--wasmtime', '/home/luap/vise/.tools/shared-hosts/vise-wasmtime-49.0.1/wasmtime',
    '--report', str(report_path), '--recover-receipts', '--timeout', '1800']
sys.exit(subprocess.run(command).returncode)
