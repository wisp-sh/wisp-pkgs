#!/usr/bin/env python3
"""Refresh notices on a verified ts-rust output without rerunning its compiler."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tarfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from build import verified
from package_support import artifact, digest, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    report, files = verified(out, 'ts-rust')
    before = {p.relative_to(out).as_posix(): digest(p) for p in files}
    prior_report = (out / 'report.json').read_bytes()
    spec = importlib.util.spec_from_file_location('ts_rust_recipe', HERE / 'build.py')
    recipe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(recipe)
    pins = json.loads((HERE / 'source.json').read_text())
    cache = ROOT / '.cache/ts-rust'
    source, _ = recipe.upstream(cache / pins['archive'], cache, pins)
    vendored, _ = recipe.vendor(pins, cache, True)
    compiler = Path(json.loads((out / 'compiler-compatibility.json').read_text())['runnerPath']).parents[1]
    old_notices = json.loads((out / 'notice-inputs.json').read_text())
    expected = ['dependencies/name-to-handle-at-0.1.0/LICENSES/Apache-2.0.txt',
                'dependencies/name-to-handle-at-0.1.0/LICENSES/MIT.txt']
    if set(expected).issubset(r['path'] for r in old_notices):
        print('License-directory notices already retained; verified output unchanged.')
        return
    evidence = out / 'evidence'
    evidence.mkdir(exist_ok=True)
    (evidence / 'before-notice-fix-report.json').write_bytes(prior_report)
    report.update(status='blocked', blockers=['Notice refresh in progress'])
    write_json(out / 'report.json', report)
    start = time.monotonic()
    notices = recipe.copy_notices(source, vendored, compiler, out)
    previous = {r['path']: r for r in old_notices}
    current = {r['path']: r for r in notices}
    if any(current.get(name) != record for name, record in previous.items()):
        raise RuntimeError('Previously retained notices changed')
    added = sorted(set(current) - set(previous))
    if added != expected:
        raise RuntimeError('Unexpected notice inventory additions: ' + repr(added))
    shutil.copytree(out / 'notices', out / 'npm/notices', dirs_exist_ok=True)
    pending = out / 'ts-rust-wasm.tgz.pending'
    recipe.npm_archive(out / 'npm', pending)
    with tarfile.open(pending) as archive:
        for item in notices:
            payload = archive.extractfile('package/notices/' + item['path']).read()
            if len(payload) != item['bytes'] or hashlib.sha256(payload).hexdigest() != item['sha256']:
                raise RuntimeError('Npm notice mismatch: ' + item['path'])
    pending.replace(out / 'ts-rust-wasm.tgz')
    write_json(out / 'recipe-inputs.json', {
        p.relative_to(HERE).as_posix(): digest(p) for p in sorted(HERE.rglob('*'))
        if p.is_file() and '__pycache__' not in p.parts
        and 'evidence' not in p.relative_to(HERE).parts})
    allowed = {'notice-inputs.json', 'recipe-inputs.json', 'ts-rust-wasm.tgz'}
    changed = [name for name, sha in before.items() if digest(out / name) != sha]
    if set(changed) - allowed:
        raise RuntimeError('Unexpected artifact changes: ' + repr(changed))
    record = dict(kind='notice-only-refresh', priorReportSha256=hashlib.sha256(prior_report).hexdigest(),
                  previousNoticeCount=len(old_notices), noticeCount=len(notices),
                  addedNotices=[current[name] for name in added], changedPriorArtifacts=changed,
                  unchangedPriorArtifactCount=len(before)-len(changed),
                  compilerAndRuntimeRerun=False,
                  reason='Include license-directory descendants for the complete locked-dependency notice inventory.')
    write_json(evidence / 'notice-directory-fix.json', record)
    shutil.copyfile(HERE / 'refresh_notices.py', evidence / 'refresh_notices.py')
    log = 'Validated previous successful output and pins; regenerated and byte-checked all ' + str(len(notices)) + ' notices; compiler/runtime artifacts unchanged.\n'
    (out / 'logs/notice-refresh.log').write_text(log)
    for test in report['tests']:
        if test['name'] == 'npm archive contains every exact notice':
            test['observed'] = len(notices)
    report['tests'].append(dict(name='license-directory descendants preserved byte for byte', passed=True, observed=added))
    report['commands'].append(dict(argv=[sys.executable, str(HERE / 'refresh_notices.py'), '--out', str(out)],
                                   cwd=str(ROOT), exitCode=0, seconds=round(time.monotonic()-start, 3), log='logs/notice-refresh.log'))
    report.update(status='passed', blockers=[])
    report['artifacts'] = [artifact(out, p) for p in sorted(out.rglob('*')) if p.is_file()
                           and p.name != 'report.json'
                           and ('native-guards' not in p.parts or p.name == 'attempts.log')]
    write_json(out / 'report.json', report)
    print(log.strip())


if __name__ == '__main__':
    main()
