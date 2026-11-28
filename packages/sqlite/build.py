#!/usr/bin/env python3
"""Fetch pinned upstream sources, compile in Wasmtime, and test the packaged API."""
from __future__ import annotations
import argparse
import fcntl
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
SOURCE = json.loads((HERE / 'source.json').read_text())
NAME = SOURCE['name']
sys.path.insert(0, str(HERE.parents[1]))
from package_support import checkout_root, freeze_tool

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def tool_path(name, default, *aliases):
    # An explicitly supplied path must pass validation; never fall back on failure.
    for variable in (name, *aliases):
        if variable in os.environ:
            return Path(os.environ[variable])
    return Path(default)


def sqlite_notice(source):
    data = Path(source).read_bytes()
    marker = data.index(b'The author disclaims copyright to this source code.')
    start = data.rfind(b'/*', 0, marker)
    end = data.index(b'*/', marker) + 2
    if start < 0:
        raise RuntimeError('SQLite dedication comment is missing')
    # Keep the complete comment and its original line ending byte for byte.
    if data[end:end+2] == b'\r\n':
        end += 2
    elif data[end:end+1] == b'\n':
        end += 1
    block = data[start:end]
    for words in [b'May you do good and not evil.',
                  b'May you find forgiveness for yourself and forgive others.',
                  b'May you share freely, never taking more than you give.']:
        if words not in block:
            raise RuntimeError('SQLite dedication is incomplete')
    return block


def encode_wave_string(text):
    def escape(match):
        if match[1] is not None:
            return r'\u{' + match[1] + '}'
        return {r'\b': r'\u{8}', r'\f': r'\u{c}'}.get(match[0], match[0])
    return re.sub(r'\\(?:u([0-9a-fA-F]{4})|.)', escape, json.dumps(text, ensure_ascii=False))


def decode_wave_string(text):
    # Wasmtime prints WAVE strings, whose Unicode escapes use braces. Match
    # escaped pairs first so a literal backslash-u is never interpreted twice.
    def escape(match):
        if match[1] is not None:
            return json.dumps(chr(int(match[1], 16)))[1:-1]
        return r'\u0000' if match[0] == r'\0' else match[0]
    return json.loads(re.sub(r'\\(?:u\{([0-9a-fA-F]+)\}|.)', escape, text))


def verify_notice_archives(out):
    expected = {p.name: p.read_bytes() for p in (out / 'licenses').iterdir() if p.is_file()}
    results = {}
    for filename in ['rust.crate', 'node.tgz']:
        with tarfile.open(out / 'library' / filename) as archive:
            for name, contents in expected.items():
                matches = [member for member in archive.getmembers() if member.name.endswith('/notices/' + name)]
                if len(matches) != 1 or archive.extractfile(matches[0]).read() != contents:
                    raise RuntimeError(f'{filename} missing or changed license: {name}')
        results[filename] = len(expected)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    (out / 'logs').mkdir(exist_ok=True)
    (out / 'tmp').mkdir(exist_ok=True)
    environment = dict(os.environ, TMPDIR=str(out / 'tmp'))
    report = {'schemaVersion': 1, 'name': NAME, 'version': SOURCE['version'],
              'status': 'blocked', 'artifacts': [], 'tests': [], 'blockers': [], 'commands': []}
    def run(label, argv):
        argv = [str(arg) for arg in argv]
        log = out / 'logs' / (label + '.log')
        started = time.monotonic()
        with log.open('w') as stream:
            stream.write(json.dumps(argv) + '\n')
            stream.flush()
            result = subprocess.run(argv, stdout=subprocess.PIPE, stderr=stream,
                                    text=True, env=environment)
            stream.write(result.stdout)
        report['commands'].append({'name': label, 'argv': argv, 'returncode': result.returncode,
                                   'log': str(log.relative_to(out)), 'seconds': round(time.monotonic()-started, 3)})
        if result.returncode:
            raise RuntimeError(f'{label} exited {result.returncode}: {log.read_text()[-5000:]}')
        return result.stdout
    def check(name, condition, observed):
        report['tests'].append({'name': name, 'passed': bool(condition), 'observed': observed})
        if not condition:
            raise RuntimeError(f'{name}: {observed}')
    try:
        buildtools = Path(os.environ.get('WISP_BUILDTOOLS_ROOT', checkout_root('wisp-buildtools', 'vise-buildtools'))).resolve()
        vise = Path(os.environ.get('WISP_ROOT', checkout_root('wisp', 'vise'))).resolve()
        host = Path(os.environ.get('WISP_WASMTIME', vise / '.tools/shared-hosts/vise-wasmtime-49.0.1/wasmtime'))
        if not host.is_file():
            host = vise / '.tools/shared-hosts/vise-wasmtime-49.0.1/wasmtime'
        compiler = Path(os.environ.get('WISP_CLANG', buildtools / 'clang/.toolchains/build-p3/bin/clang-wasm.component'))
        sdk = Path(os.environ.get('WISP_WASI_SDK', buildtools / 'clang/.toolchains/wasi-sdk-34.0-x86_64-linux')).resolve()
        tool = buildtools / 'wasm-tools/dist/wasm-tools.wasm'
        adapter = tool_path('WISP_PREVIEW1_ADAPTER', buildtools / 'wasm-tools/dist/wasi_snapshot_preview1.reactor.wasm', 'VISE_PREVIEW1_ADAPTER').resolve()
        wisp = tool_path('WISP_CLI', vise / 'target/debug/wisp', 'WISP')
        environment.setdefault('WISP_NODE', str(vise / '.tools/build/node-v24.20.0-linux-x64/bin/node'))
        environment.setdefault('WISP_JCO', str(vise / '.tools/library-js/node_modules/.bin/jco'))
        for required in [host, compiler, tool, adapter, wisp, sdk / 'share/wasi-sysroot/lib/wasm32-wasip1/libc.a']:
            if not required.is_file():
                raise RuntimeError(f'missing required tool or target runtime: {required}')
        sys.path.insert(0, str(buildtools))
        from llvm.shared import preload_args, manifest
        import wasm_tools
        os.environ['WISP_WASMTIME'] = str(host)
        environment['WISP_WASMTIME'] = str(host)
        provider = manifest()
        cache = HERE / '.cache'
        cache.mkdir(exist_ok=True)
        archive = cache / SOURCE['archive']
        if not archive.is_file():
            if args.offline:
                raise RuntimeError(f'offline source archive is missing: {archive}')
            download = archive.with_suffix(archive.suffix + '.download')
            urllib.request.urlretrieve(SOURCE['url'], download)
            if sha(download) != SOURCE['sha256']:
                raise RuntimeError('upstream source archive checksum mismatch')
            download.replace(archive)
        if sha(archive) != SOURCE['sha256']:
            raise RuntimeError('cached upstream source archive checksum mismatch')
        source_root = out / 'source'
        if source_root.exists():
            shutil.rmtree(source_root)
        source_root.mkdir()
        if archive.suffix == '.zip':
            with zipfile.ZipFile(archive) as opened:
                opened.extractall(source_root)
        else:
            with tarfile.open(archive) as opened:
                opened.extractall(source_root, filter='data')
        upstream = next(source_root.iterdir())
        includes = upstream if NAME == 'sqlite' else upstream / 'src'
        wrapper = HERE / ('wrapper.c' if NAME == 'sqlite' else 'wrapper.cpp')
        shutil.copy2(wrapper, out / wrapper.name)
        shutil.copy2(HERE / 'source.json', out / 'source.json')
        shutil.copy2(HERE / 'compiler-bootstrap.json', out / 'compiler-bootstrap.json')
        (out / 'wit').mkdir(exist_ok=True)
        shutil.copy2(HERE / 'package.wit', out / 'wit/package.wit')
        if (out / 'licenses').exists():
            shutil.rmtree(out / 'licenses')
        (out / 'licenses').mkdir()
        if NAME == 'pugixml':
            shutil.copy2(upstream / 'LICENSE.md', out / 'licenses/pugixml.txt')
        else:
            block = sqlite_notice(upstream / 'sqlite3.c')
            (out / 'licenses/sqlite.txt').write_bytes(block)
            (out / 'licenses/sqlite-provenance.txt').write_text(
                f'SQLite {SOURCE["version"]}, {SOURCE["url"]}\n'
                f'Archive SHA-256: {SOURCE["sha256"]}\n'
                f'File: {upstream.name}/sqlite3.c\n'
                f'Complete copyright disclaimer and blessing comment, preserved verbatim.\n'
                f'Comment SHA-256: {hashlib.sha256(block).hexdigest()}\n')
            check('complete upstream SQLite dedication retained verbatim',
                  (out / 'licenses/sqlite.txt').read_bytes() == block,
                  {'sha256': hashlib.sha256(block).hexdigest(), 'bytes': len(block)})
        # The linked libc/libc++ and preview1 adapter are prebuilt target runtimes;
        # every project source line is compiled by Clang executing in Wasmtime.
        notices = buildtools / 'llvm/licenses/sdk'
        if notices.is_dir():
            for notice in sorted(notices.rglob('*')):
                if notice.is_file() and notice.name != 'receipts.json':
                    filename = 'wasi-sdk-' + str(notice.relative_to(notices)).replace('/', '__')
                    shutil.copy2(notice, out / 'licenses' / filename)
        adapter_notice = buildtools / 'wasm-tools/dist/licenses/Wasmtime-LICENSE'
        if adapter_notice.is_file():
            shutil.copy2(adapter_notice, out / 'licenses/Wasmtime-LICENSE')
        flags = (['-DSQLITE_OS_OTHER=1', '-DSQLITE_THREADSAFE=0', '-DSQLITE_TEMP_STORE=3',
                  '-DSQLITE_OMIT_LOAD_EXTENSION', '-DSQLITE_OMIT_WAL', '-DSQLITE_OMIT_DEPRECATED']
                 if NAME == 'sqlite' else ['-std=c++11'])
        receipt = {'compiler': str(compiler), 'compilerSha256': sha(compiler), 'host': str(host),
                   'hostSha256': sha(host), 'compilerHostTarget': 'wasm32-wasip3',
                   'applicationTarget': 'wasm32-wasip1', 'optimization': '-O1',
                   'llvmRevision': provider['llvmRevision'], 'sharedLlvmModules': provider['coreModules'],
                   'sdkVersion': (sdk / 'VERSION').read_text(), 'source': SOURCE,
                   'adapterSha256': sha(adapter), 'flags': flags,
                   'targetRuntimeArchives': {str(p.relative_to(sdk)): sha(p) for p in [
                       sdk / 'share/wasi-sysroot/lib/wasm32-wasip1/libc.a',
                       sdk / 'lib/clang/23/lib/wasm32-unknown-wasip1/libclang_rt.builtins.a',
                       *([] if NAME == 'sqlite' else [
                           sdk / 'share/wasi-sysroot/lib/wasm32-wasip1/noeh/libc++.a',
                           sdk / 'share/wasi-sysroot/lib/wasm32-wasip1/noeh/libc++abi.a'])]}}
        (out / 'compiler-receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
        lock_path = HERE.parents[1] / '.cache/compiler-memory.lock'
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        with lock_path.open('a') as compiler_lock:
            fcntl.flock(compiler_lock, fcntl.LOCK_EX)
            run('compile', [host, 'run', '-S', 'p3=y', *preload_args(),
                 '--dir', f'{out}::/work', '--dir', f'{sdk}::/sdk',
                 '--dir', f'{buildtools / "clang/include"}::/headers', compiler,
                 f'/work/{wrapper.name}', '-o', '/work/core.wasm', '-O1', '-I',
                 f'/work/{includes.relative_to(out)}', '-I', '/headers',
                 '--wasi-sysroot', '/sdk/share/wasi-sysroot', *flags])
        run('validate-core', wasm_tools.command('validate', out / 'core.wasm'))
        run('embed', wasm_tools.command('component', 'embed', out / 'wit', out / 'core.wasm', '-o', out / 'embedded.wasm'))
        run('component', wasm_tools.command('component', 'new', out / 'embedded.wasm', '--adapt', f'wasi_snapshot_preview1={adapter}', '-o', out / 'component.wasm'))
        run('validate-component', wasm_tools.command('validate', out / 'component.wasm'))
        smoke = run('smoke-component', [host, 'run', '--invoke', 'smoke()', out / 'component.wasm']).strip()
        check('component smoke returns 42', smoke == '42', smoke)
        def invoke(label, function, *values):
            wave = function + '(' + ', '.join(encode_wave_string(value) for value in values) + ')'
            text = run(label, [host, 'run', '--invoke', wave, out / 'component.wasm']).strip()
            return decode_wave_string(text)
        if NAME == 'sqlite':
            result = json.loads(invoke('query', 'query', 'CREATE TABLE t(v INTEGER); INSERT INTO t VALUES(20),(22); SELECT sum(v) AS total FROM t;'))
            check('create insert query', result == {'rows': [{'total': '42'}], 'changes': 2}, result)
            result = json.loads(invoke('query-unicode', 'query', "SELECT 'λ and \"quotes\"' AS text, NULL AS missing;"))
            check('Unicode JSON strings and null', result == {'rows': [{'text': 'λ and "quotes"', 'missing': None}], 'changes': 0}, result)
            result = json.loads(invoke('query-error', 'query', 'SELECT * FROM missing;'))
            check('SQL errors returned', result.get('error') == 'no such table: missing', result)
            cases = json.loads((HERE / 'query_cases.json').read_text())
            for index, case in enumerate(cases):
                raw = invoke(f'query-edge-{index}', 'query', case['sql'])
                result = json.loads(raw)
                check(case['name'], result == case['expected'], result)
                if 'rawContains' in case:
                    check(case['name'] + ' JSON escape', case['rawContains'] in raw, raw)
        else:
            result = invoke('xpath', 'select', '<items><item n="20"/><item n="22"/></items>', '/items/item[@n > 20]')
            check('XPath predicate and serialization', result == '<item n="22"/>', result)
            result = invoke('xpath-unicode', 'select', '<root><name>λ</name><name>世界</name></root>', '/root/name/text()')
            check('Unicode and multiple XPath results', result == 'λ\n世界', result)
            result = invoke('xml-error', 'select', '<root>', '/')
            check('XML errors returned', result == 'Start-end tags mismatch', result)
        recipe_checks = run('recipe-regressions', [sys.executable, HERE / 'recipe_checks.py', upstream])
        check('recipe overrides and complete SQLite license extraction', json.loads(recipe_checks)['passed'], json.loads(recipe_checks))
        (out / 'wisp.toml').write_text(f'[package]\nname = "wisp:{NAME}"\nversion = "{SOURCE["version"] if NAME == "sqlite" else "1.16.0"}"\n\n[component]\npath = "component.wasm"\nsha256 = "{sha(out / "component.wasm")}"\n')
        with (out / 'wisp.toml').open('a') as manifest_file:
            notice_files = [str(p.relative_to(out)) for p in sorted((out / 'licenses').rglob('*')) if p.is_file()]
            manifest_file.write('\n[metadata]\nlicense = ' + json.dumps('Public-Domain' if NAME == 'sqlite' else 'MIT') + '\n')
            manifest_file.write('repository = ' + json.dumps('https://www.sqlite.org/' if NAME == 'sqlite' else 'https://github.com/zeux/pugixml') + '\n')
            manifest_file.write('notice-files = ' + json.dumps(notice_files) + '\n')
        selected_wisp = wisp
        wisp = freeze_tool(wisp)
        environment['WISP_CLI'] = str(wisp)
        report['packagingTool'] = {'selectedPath': str(selected_wisp), 'path': str(wisp), 'sha256': sha(wisp)}
        run('wisp-inspect', [wisp, 'inspect', out / 'component.wasm'])
        if (out / 'library').exists():
            shutil.rmtree(out / 'library')
        run('wisp-library-pack', [wisp, 'library', 'pack', out, '--out', out / 'library'])
        run('wisp-library-validate', [wisp, 'library', 'validate', out / 'library'])
        node_smoke = run('node-library-smoke', [environment['WISP_NODE'], HERE / 'smoke.mjs', out / 'library/node/index.js'])
        check('generated Node library repeated calls', json.loads(node_smoke)['smoke'] == 42, json.loads(node_smoke))
        check('frozen Wisp CLI unchanged through pack and validate', sha(wisp) == report['packagingTool']['sha256'], report['packagingTool'])
        notices_verified = verify_notice_archives(out)
        check('standalone Rust and npm archives retain exact license bytes', True, notices_verified)
        paths = [out / 'component.wasm', out / 'core.wasm', out / 'wisp.toml', out / 'wit/package.wit', out / 'source.json', out / 'compiler-receipt.json', out / 'compiler-bootstrap.json',
                 *sorted((out / 'licenses').rglob('*')), *sorted((out / 'library').rglob('*'))]
        report['artifacts'] = [{'path': str(p.relative_to(out)), 'sha256': sha(p)} for p in paths if p.is_file()]
        report['status'] = 'passed'
    except Exception as error:
        report['blockers'].append(str(error))
        print(error, file=sys.stderr)
    (out / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n')
    print(f'{NAME}: {report["status"]}; report: {out / "report.json"}')
    return 0 if report['status'] == 'passed' else 1

if __name__ == '__main__':
    raise SystemExit(main())
