#!/usr/bin/env python3
"""Build Nayuki QR Code generator using Wasmtime-hosted Clang and package it."""
from __future__ import annotations
import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import urllib.request

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from package_support import artifact, digest, environment, native_guards, run, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    spec = json.loads((HERE / 'source.json').read_text())
    report = dict(schemaVersion=1, name=spec['name'], version=spec['version'],
                  status='blocked', commands=[], tests=[], artifacts=[], blockers=[],
                  scope='QR SVG Component and generated npm/Rust libraries',
                  limitations=['Text input only; no ECI segments or binary API.',
                               'Exact ECC, automatic mask and version; quiet-zone 0..32 modules.',
                               'Embedded NUL is rejected. Input capacity depends on encoding and ECC.'])
    def check(name, condition, observed=None):
        report['tests'].append(dict(name=name, passed=bool(condition), observed=observed))
        write_json(out / 'report.json', report)
        if not condition:
            raise RuntimeError(name + ': ' + str(observed))
    try:
        env = environment()
        def execute(label, argv, **kwargs):
            return run(argv, out=out, label=label, report=report, env=env, timeout=3600, **kwargs)
        cache = HERE / '.cache'
        cache.mkdir(exist_ok=True)
        archive = cache / spec['archive']
        if not archive.is_file():
            if args.offline:
                raise RuntimeError('missing offline source archive: ' + str(archive))
            pending = archive.with_suffix('.download')
            urllib.request.urlretrieve(spec['url'], pending)
            if digest(pending) != spec['sha256']:
                raise RuntimeError('upstream source checksum mismatch')
            pending.replace(archive)
        if digest(archive) != spec['sha256']:
            raise RuntimeError('cached source checksum mismatch')
        source = out / 'source'
        if source.exists():
            shutil.rmtree(source)
        source.mkdir()
        with tarfile.open(archive) as opened:
            opened.extractall(source, filter='data')
        upstream = source / 'QR-Code-generator-1.8.0'
        shutil.copyfile(HERE / 'wrapper.c', out / 'wrapper.c')
        shutil.copyfile(HERE / 'source.json', out / 'source.json')
        (out / 'wit').mkdir(exist_ok=True)
        shutil.copyfile(HERE / 'package.wit', out / 'wit/package.wit')
        buildtools = Path(env['WISP_BUILDTOOLS_ROOT'])
        sdk = Path(env.get('WISP_WASI_SDK', buildtools / 'clang/.toolchains/wasi-sdk-34.0-x86_64-linux')).resolve()
        compiler = Path(env['WISP_CLANG'])
        host = Path(env['WISP_WASMTIME'])
        adapter = Path(env['WISP_PREVIEW1_ADAPTER'])
        sys.path.insert(0, str(buildtools))
        from llvm.shared import preload_args, manifest
        import wasm_tools
        os.environ['WISP_WASMTIME'] = str(host)
        licenses = out / 'licenses'
        if licenses.exists():
            shutil.rmtree(licenses)
        licenses.mkdir()
        # Upstream puts its complete MIT grant in each implementation file.
        shutil.copyfile(upstream / 'c/qrcodegen.c', licenses / 'qrcodegen-c.txt')
        shutil.copyfile(upstream / 'c/qrcodegen.h', licenses / 'qrcodegen-h.txt')
        for path in sorted((buildtools / 'llvm/licenses/sdk').rglob('*')):
            if path.is_file() and path.name != 'receipts.json':
                name = str(path.relative_to(buildtools / 'llvm/licenses/sdk')).replace('/', '__')
                shutil.copyfile(path, licenses / ('wasi-sdk-' + name))
        shutil.copyfile(buildtools / 'wasm-tools/dist/licenses/Wasmtime-LICENSE', licenses / 'Wasmtime-LICENSE')
        execute('python-reference', [sys.executable, HERE / 'reference_cases.py', upstream, out / 'reference-cases.json'])
        guarded, attempts = native_guards(out, env)
        with (ROOT / '.cache/compiler-memory.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            run([host, 'run', '-S', 'p3=y', *preload_args(), '--dir', f'{out}::/work',
                 '--dir', f'{sdk}::/sdk', '--dir', f'{buildtools / "clang/include"}::/headers', compiler,
                 '/work/wrapper.c', '-o', '/work/core.wasm', '-O1',
                 '-I', '/work/source/QR-Code-generator-1.8.0/c', '-I', '/headers',
                 '--wasi-sysroot', '/sdk/share/wasi-sysroot'], out=out,
                label='compile', report=report, env=guarded, timeout=3600)
        check('no native application compiler invoked', not attempts.exists() or not attempts.read_text())
        write_json(out / 'compiler-receipt.json', dict(
            source=spec, compiler=str(compiler), compilerSha256=digest(compiler),
            host=str(host), hostSha256=digest(host), compilerHostTarget='wasm32-wasip3',
            applicationTarget='wasm32-wasip1', optimization='-O1', llvm=manifest(),
            wrapperSha256=digest(HERE / 'wrapper.c'), witSha256=digest(HERE / 'package.wit'),
            adapterSha256=digest(adapter), sdkVersion=(sdk / 'VERSION').read_text(),
            targetRuntimeArchives={str(path.relative_to(sdk)): digest(path) for path in (
                sdk / 'share/wasi-sysroot/lib/wasm32-wasip1/libc.a',
                sdk / 'lib/clang/23/lib/wasm32-unknown-wasip1/libclang_rt.builtins.a')},
            coreSha256=digest(out / 'core.wasm'), nativeApplicationCompilerUsed=False))
        execute('validate-core', wasm_tools.command('validate', out / 'core.wasm'))
        execute('embed', wasm_tools.command('component', 'embed', out / 'wit', out / 'core.wasm', '-o', out / 'embedded.wasm'))
        execute('component', wasm_tools.command('component', 'new', out / 'embedded.wasm', '--adapt',
                f'wasi_snapshot_preview1={adapter}', '-o', out / 'component.wasm'))
        execute('validate-component', wasm_tools.command('validate', out / 'component.wasm'))
        smoke = execute('component-smoke', [host, 'run', '--invoke', 'smoke()', out / 'component.wasm'])
        check('component smoke returns 42', smoke.stdout.strip() == '42', smoke.stdout.strip())
        notice_files = [str(path.relative_to(out)) for path in sorted(licenses.iterdir())]
        (out / 'wisp.toml').write_text('[package]\nname = "wisp:qrcodegen"\nversion = "1.8.0"\n\n'
            '[component]\npath = "component.wasm"\nsha256 = ' + json.dumps(digest(out / 'component.wasm'))
            + '\n\n[metadata]\nlicense = "MIT"\nrepository = ' + json.dumps(spec['repository'])
            + '\nnotice-files = ' + json.dumps(notice_files) + '\n')
        wisp = env['WISP_CLI']
        report['packagingTool'] = dict(path=wisp, sha256=digest(Path(wisp)))
        execute('wisp-inspect', [wisp, 'inspect', out / 'component.wasm'])
        if (out / 'library').exists():
            shutil.rmtree(out / 'library')
        with (ROOT / '.cache/compiler-memory.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            execute('wisp-library-pack', [wisp, 'library', 'pack', out, '--out', out / 'library'])
            execute('wisp-library-validate', [wisp, 'library', 'validate', out / 'library'])
        observed = execute('node-library', [env['WISP_NODE'], HERE / 'check-library.mjs',
                    out / 'library/node/index.js', out / 'reference-cases.json', out / 'examples'])
        checks = json.loads(observed.stdout)
        check('QR matrices match pinned upstream Python reference', len(checks['referenceCases']) == 17, checks)
        for filename in ['node.tgz', 'rust.crate']:
            with tarfile.open(out / 'library' / filename) as opened:
                for path in licenses.iterdir():
                    matches = [m for m in opened.getmembers() if m.name.endswith('/notices/' + path.name)]
                    check(filename + ' retains ' + path.name,
                          len(matches) == 1 and opened.extractfile(matches[0]).read() == path.read_bytes())
        paths = [out / name for name in ('core.wasm', 'component.wasm', 'wisp.toml', 'source.json',
                 'compiler-receipt.json', 'wit/package.wit', 'reference-cases.json')]
        paths += [path for directory in ('licenses', 'library', 'examples')
                  for path in sorted((out / directory).rglob('*')) if path.is_file()]
        report['artifacts'] = [artifact(out, path) for path in paths]
        report['status'] = 'passed'
    except Exception as error:
        report['blockers'].append(str(error))
        print(error, file=sys.stderr)
    write_json(out / 'report.json', report)
    print('qrcodegen: ' + report['status'] + '; report: ' + str(out / 'report.json'))
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
