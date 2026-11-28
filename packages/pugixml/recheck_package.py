#!/usr/bin/env python3
"""Revalidate and repackage the recorded pugixml component without compiling it."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from build import HERE, SOURCE, freeze_tool, sha, tool_path, verify_notice_archives


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    report = json.loads((out / 'report.json').read_text())
    if report['status'] != 'passed':
        raise RuntimeError('reuse requires a previously passed build report')
    # Validate every previously recorded artifact before trusting its build evidence.
    for artifact in report['artifacts']:
        if sha(out / artifact['path']) != artifact['sha256']:
            raise RuntimeError('reuse artifact changed: ' + artifact['path'])
    for filename in ['wrapper.cpp', 'source.json', 'compiler-bootstrap.json']:
        if (out / filename).read_bytes() != (HERE / filename).read_bytes():
            raise RuntimeError('reuse build input changed: ' + filename)
    if (out / 'wit/package.wit').read_bytes() != (HERE / 'package.wit').read_bytes():
        raise RuntimeError('reuse WIT changed')
    if sha(HERE / '.cache' / SOURCE['archive']) != SOURCE['sha256']:
        raise RuntimeError('reuse source archive checksum mismatch')
    upstream = next((out / 'source').iterdir())
    if (upstream / 'LICENSE.md').read_bytes() != (out / 'licenses/pugixml.txt').read_bytes():
        raise RuntimeError('upstream pugixml notice changed')
    original = sha(out / 'component.wasm')
    report['reusedComponent'] = {'sha256': original,
        'reason': 'Recipe override and notice checks only; project source, wrapper, WIT, and recorded artifacts unchanged.',
        'compilerReceipt': 'compiler-receipt.json'}
    report['status'] = 'blocked'
    report['blockers'] = []
    report['artifacts'] = []
    run_prefix = 'recheck-' + str(time.time_ns())
    environment = dict(os.environ, TMPDIR=str(out / 'tmp'))
    vise = Path(os.environ.get('WISP_ROOT', Path.home() / 'vise'))
    buildtools = Path(os.environ.get('WISP_BUILDTOOLS_ROOT', Path.home() / 'vise-buildtools'))
    host = tool_path('WISP_WASMTIME', vise / '.tools/shared-hosts/vise-wasmtime-49.0.1/wasmtime')
    wisp = tool_path('WISP_CLI', vise / 'target/debug/wisp', 'WISP')
    adapter = tool_path('WISP_PREVIEW1_ADAPTER', buildtools / 'wasm-tools/dist/wasi_snapshot_preview1.reactor.wasm', 'VISE_PREVIEW1_ADAPTER').resolve()
    environment.setdefault('WISP_NODE', str(vise / '.tools/build/node-v24.20.0-linux-x64/bin/node'))
    environment.setdefault('WISP_JCO', str(vise / '.tools/library-js/node_modules/.bin/jco'))
    environment['WISP_WASMTIME'] = str(host)

    def run(label, argv):
        argv = [str(arg) for arg in argv]
        log = out / 'logs' / (run_prefix + '-' + label + '.log')
        started = time.monotonic()
        with log.open('w') as stream:
            stream.write(json.dumps(argv) + '\n')
            stream.flush()
            result = subprocess.run(argv, stdout=subprocess.PIPE, stderr=stream,
                                    text=True, env=environment)
            stream.write(result.stdout)
        report['commands'].append({'name': run_prefix + '-' + label, 'argv': argv,
            'returncode': result.returncode, 'log': str(log.relative_to(out)),
            'seconds': round(time.monotonic() - started, 3)})
        if result.returncode:
            raise RuntimeError(f'{label}: {log.read_text()[-5000:]}')
        return result.stdout.strip()

    def check(name, condition, observed):
        report['tests'].append({'name': 'recheck ' + name, 'passed': bool(condition), 'observed': observed})
        if not condition:
            raise RuntimeError(name + ': ' + str(observed))

    try:
        for path in [host, wisp, adapter]:
            if not path.is_file():
                raise RuntimeError('missing explicit tool path: ' + str(path))
        os.environ['WISP_WASMTIME'] = str(host)
        sys.path.insert(0, str(buildtools))
        import wasm_tools
        result = json.loads(run('recipe-regressions', [sys.executable, HERE / 'recipe_checks.py', upstream]))
        check('tool overrides and SQLite notice extraction', result['passed'], result)
        run('validate-core', wasm_tools.command('validate', out / 'core.wasm'))
        adapted = out / 'tmp/rechecked-component.wasm'
        run('adapter-override', wasm_tools.command('component', 'new', out / 'embedded.wasm',
            '--adapt', f'wasi_snapshot_preview1={adapter}', '-o', adapted))
        check('adapter override recreates identical component', sha(adapted) == original, sha(adapted))
        run('validate-component', wasm_tools.command('validate', out / 'component.wasm'))
        result = run('smoke-component', [host, 'run', '--invoke', 'smoke()', out / 'component.wasm'])
        check('component smoke', result == '42', result)
        for label, xml, xpath, expected in [
            ('xpath', '<items><item n="20"/><item n="22"/></items>', '/items/item[@n > 20]', '<item n="22"/>'),
            ('unicode', '<root><name>λ</name><name>世界</name></root>', '/root/name/text()', 'λ\n世界'),
            ('xml-error', '<root>', '/', 'Start-end tags mismatch')]:
            wave = 'select(' + json.dumps(xml, ensure_ascii=False) + ', ' + json.dumps(xpath) + ')'
            result = json.loads(run(label, [host, 'run', '--invoke', wave, out / 'component.wasm']))
            check(label, result == expected, result)
        selected_wisp = wisp
        wisp = freeze_tool(wisp)
        environment['WISP_CLI'] = str(wisp)
        report['packagingTool'] = {'selectedPath': str(selected_wisp), 'path': str(wisp), 'sha256': sha(wisp)}
        run('wisp-inspect', [wisp, 'inspect', out / 'component.wasm'])
        shutil.rmtree(out / 'library')
        run('wisp-library-pack', [wisp, 'library', 'pack', out, '--out', out / 'library'])
        run('wisp-library-validate', [wisp, 'library', 'validate', out / 'library'])
        result = json.loads(run('node-library-smoke', [environment['WISP_NODE'], HERE / 'smoke.mjs', out / 'library/node/index.js']))
        check('Node repeated calls and errors', result['smoke'] == 42, result)
        check('frozen Wisp CLI preserved through pack and validate', sha(wisp) == report['packagingTool']['sha256'], report['packagingTool'])
        result = verify_notice_archives(out)
        check('Rust and npm exact upstream and runtime notices', True, result)
        check('compiled component preserved', sha(out / 'component.wasm') == original, original)
        paths = [out / 'component.wasm', out / 'core.wasm', out / 'wisp.toml', out / 'wit/package.wit',
            out / 'source.json', out / 'compiler-receipt.json', out / 'compiler-bootstrap.json',
            *sorted((out / 'licenses').rglob('*')), *sorted((out / 'library').rglob('*'))]
        report['artifacts'] = [{'path': str(p.relative_to(out)), 'sha256': sha(p)} for p in paths if p.is_file()]
        report['status'] = 'passed'
    except Exception as error:
        report['blockers'].append(str(error))
        print(error, file=sys.stderr)
    (out / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n')
    print(f'pugixml: {report["status"]}; report: {out / "report.json"}')
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
