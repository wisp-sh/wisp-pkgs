#!/usr/bin/env python3
"""Build pinned Zstandard with Wasmtime-hosted Clang and admit Wisp packages."""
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


def notices(upstream, buildtools, out):
    dest = out / 'licenses'
    if dest.exists(): shutil.rmtree(dest)
    dest.mkdir()
    for name in ['LICENSE', 'COPYING']:
        shutil.copyfile(upstream / name, dest / ('zstd-' + name))
    # Retain the complete copyright/license comment, with the referenced full
    # BSD/GPL texts above. The implementation header exceeds Wisp's notice cap.
    header = (upstream / 'lib/common/xxhash.h').read_bytes()
    if not header.startswith(b'/*'):
        raise RuntimeError('xxHash copyright comment is missing')
    notice = header[:header.index(b'*/') + 2] + b'\n'
    if b'Copyright (c) Yann Collet' not in notice or b'COPYING' not in notice:
        raise RuntimeError('xxHash copyright/license comment is incomplete')
    (dest / 'zstd-xxhash.txt').write_bytes(notice)
    sdk_notices = buildtools / 'llvm/licenses/sdk'
    if not sdk_notices.is_dir(): raise RuntimeError('missing WASI SDK notices')
    for path in sorted(sdk_notices.rglob('*')):
        if path.is_file() and path.name != 'receipts.json':
            shutil.copyfile(path, dest / ('wasi-sdk-' + path.relative_to(sdk_notices).as_posix().replace('/', '__')))
    adapter_notice = buildtools / 'wasm-tools/dist/licenses/Wasmtime-LICENSE'
    shutil.copyfile(adapter_notice, dest / 'Wasmtime-LICENSE')


def collect_artifacts(out):
    paths = [out / name for name in ('core.wasm', 'component.wasm', 'wisp.toml',
             'source.json', 'compiler-receipt.json', 'wit/package.wit',
             'consumers/report.json', 'consumers/package-lock.json', 'consumers/rust/Cargo.lock')]
    for directory in ('licenses', 'interop', 'library', 'rust-guest', 'consumers/logs'):
        paths.extend(sorted((out / directory).rglob('*')))
    return [artifact(out, path) for path in paths if path.is_file()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--offline', action='store_true')
    parser.add_argument('--reuse-core', action='store_true', help='reuse only a matching compiler/input receipt')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = dict(schemaVersion=1, name='zstd', version='1.5.7', status='blocked',
                  commands=[], tests=[], artifacts=[], blockers=[])
    def execute(label, argv, **kwargs):
        return run(argv, out=out, label=label, report=report, env=env, timeout=3600, **kwargs)
    def check(name, condition, observed=None):
        report['tests'].append(dict(name=name, passed=bool(condition), observed=observed))
        write_json(out / 'report.json', report)
        if not condition: raise RuntimeError(name + ': ' + str(observed))
    def heavy(label, argv, **kwargs):
        with (ROOT / '.cache/compiler-memory.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return execute(label, argv, **kwargs)
    try:
        env = environment()
        spec = json.loads((HERE / 'source.json').read_text())
        cache = HERE / '.cache'; cache.mkdir(exist_ok=True)
        archive = cache / spec['archive']
        if not archive.exists():
            if args.offline: raise RuntimeError('missing offline source archive')
            pending = archive.with_suffix('.download')
            urllib.request.urlretrieve(spec['url'], pending)
            if digest(pending) != spec['sha256']: raise RuntimeError('source download checksum mismatch')
            pending.replace(archive)
        if digest(archive) != spec['sha256']: raise RuntimeError('cached source checksum mismatch')
        source = out / 'source'
        if source.exists(): shutil.rmtree(source)
        source.mkdir()
        with tarfile.open(archive) as tar: tar.extractall(source, filter='data')
        upstream = source / 'zstd-1.5.7'
        buildtools = Path(env['WISP_BUILDTOOLS_ROOT'])
        sdk = Path(env.get('WISP_WASI_SDK', buildtools / 'clang/.toolchains/wasi-sdk-34.0-x86_64-linux')).resolve()
        compiler = Path(env['WISP_CLANG'])
        host = Path(env['WISP_WASMTIME'])
        adapter = Path(env['WISP_PREVIEW1_ADAPTER'])
        sys.path.insert(0, str(buildtools))
        from llvm.shared import preload_args, manifest
        import wasm_tools
        os.environ['WISP_WASMTIME'] = str(host)
        # This is upstream's unity recipe with explicit omissions. Keep zstd_ddict.c.
        template = (upstream / 'build/single_file_libs/zstd-in.c').read_text()
        template = template.replace('#ifndef __EMSCRIPTEN__\n#define ZSTD_MULTITHREAD\n#endif', '')
        template = template.replace('#define ZSTD_MULTITHREAD', '')
        for name in ['common/threading.c', 'common/pool.c', 'compress/zstdmt_compress.c',
                     'dictBuilder/cover.c', 'dictBuilder/divsufsort.c', 'dictBuilder/fastcover.c', 'dictBuilder/zdict.c']:
            template = template.replace('#include "' + name + '"', '')
        (out / 'zstd-in.c').write_text(template)
        execute('combine-modular-sources', [sys.executable, upstream / 'build/single_file_libs/combine.py',
                '-r', upstream / 'lib', '-x', 'legacy/zstd_legacy.h', '-o', out / 'zstd.c', out / 'zstd-in.c'])
        combined = (out / 'zstd.c').read_bytes() + b'\n' + (HERE / 'wrapper.c').read_bytes()
        (out / 'wrapper.c').write_bytes(combined)
        (out / 'wit').mkdir(exist_ok=True)
        shutil.copyfile(HERE / 'package.wit', out / 'wit/package.wit')
        shutil.copyfile(HERE / 'source.json', out / 'source.json')
        notices(upstream, buildtools, out)
        compile_command = [str(arg) for arg in [
            host, 'run', '-S', 'p3=y', *preload_args(), '--dir', f'{out}::/work',
            '--dir', f'{sdk}::/sdk', '--dir', f'{buildtools / "clang/include"}::/headers', compiler,
            '/work/wrapper.c', '-o', '/work/core.wasm', '-O1', '-I', '/headers',
            '--wasi-sysroot', '/sdk/share/wasi-sysroot']]
        header_roots = {'wasi': sdk / 'share/wasi-sysroot/include',
                        'resource': buildtools / 'clang/include',
                        'sdk-resource': sdk / 'lib/clang/23/include'}
        receipt = dict(source=spec, compiler=str(compiler), compilerSha256=digest(compiler),
                       host=str(host), hostSha256=digest(host), applicationTarget='wasm32-wasip1',
                       compilerHostTarget='wasm32-wasip3', optimization='-O1',
                       wrapperSha256=digest(HERE / 'wrapper.c'), translationUnitSha256=digest(out / 'wrapper.c'),
                       witSha256=digest(HERE / 'package.wit'), llvm=manifest(), adapterSha256=digest(adapter),
                       sdkVersion=(sdk / 'VERSION').read_text(),
                       compilerArguments=compile_command,
                       headers={name: {p.relative_to(directory).as_posix(): digest(p)
                                      for p in sorted(directory.rglob('*')) if p.is_file()}
                                for name, directory in header_roots.items()},
                       targetRuntimeArchives={str(p.relative_to(sdk)):digest(p) for p in [
                           sdk / 'share/wasi-sysroot/lib/wasm32-wasip1/libc.a',
                           sdk / 'share/wasi-sysroot/lib/wasm32-wasip1/crt1-reactor.o',
                           sdk / 'lib/clang/23/lib/wasm32-unknown-wasip1/libclang_rt.builtins.a']},
                       inputs={str(p.relative_to(upstream)):digest(p) for p in sorted((upstream / 'lib').rglob('*')) if p.is_file()},
                       nativeApplicationCompilerUsed=False)
        previous = out / 'compiler-receipt.json'
        reuse = args.reuse_core and previous.is_file() and (out / 'core.wasm').is_file()
        if reuse:
            old = json.loads(previous.read_text())
            reuse = old.get('inputs') == receipt and old.get('coreSha256') == digest(out / 'core.wasm')
        if not reuse:
            guarded, attempts = native_guards(out, env)
            with (ROOT / '.cache/compiler-memory.lock').open('a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                run(compile_command, out=out, label='compile', report=report,
                    env=guarded, timeout=3600)
            check('no native application compiler invoked', not attempts.exists() or not attempts.read_text(),
                  attempts.read_text() if attempts.exists() else '')
            write_json(previous, dict(inputs=receipt, coreSha256=digest(out / 'core.wasm')))
        report['reusedVerifiedCore'] = reuse
        execute('validate-core', wasm_tools.command('validate', out / 'core.wasm'))
        execute('embed', wasm_tools.command('component', 'embed', out / 'wit', out / 'core.wasm', '-o', out / 'embedded.wasm'))
        execute('component', wasm_tools.command('component', 'new', out / 'embedded.wasm', '--adapt',
                f'wasi_snapshot_preview1={adapter}', '-o', out / 'component.wasm'))
        execute('validate-component', wasm_tools.command('validate', out / 'component.wasm'))
        notice_files = [str(p.relative_to(out)) for p in sorted((out / 'licenses').iterdir())]
        (out / 'wisp.toml').write_text('[package]\nname = "wisp:zstd"\nversion = "1.5.7"\n\n[component]\npath = "component.wasm"\nsha256 = '
            + json.dumps(digest(out / 'component.wasm')) + '\n\n[metadata]\nlicense = "BSD-3-Clause OR GPL-2.0-only"\nrepository = "https://github.com/facebook/zstd"\nnotice-files = '
            + json.dumps(notice_files) + '\n')
        wisp = env['WISP_CLI']
        report['packagingTool'] = dict(path=wisp, sha256=digest(Path(wisp)))
        execute('wisp-inspect', [wisp, 'inspect', out / 'component.wasm'])
        if (out / 'library').exists(): shutil.rmtree(out / 'library')
        heavy('wisp-library-pack', [wisp, 'library', 'pack', out, '--out', out / 'library'])
        heavy('wisp-library-validate', [wisp, 'library', 'validate', out / 'library'])
        for filename in ['node.tgz', 'rust.crate']:
            with tarfile.open(out / 'library' / filename) as tar:
                for path in sorted((out / 'licenses').iterdir()):
                    matches = [m for m in tar.getmembers() if m.name.endswith('/notices/' + path.name)]
                    check(filename + ' retains ' + path.name,
                          len(matches) == 1 and tar.extractfile(matches[0]).read() == path.read_bytes())
        execute('prepare-host-fixtures', [sys.executable, HERE / 'interop.py', 'prepare', out])
        npm = execute('node-consumer', [env['WISP_NODE'], HERE / 'smoke.mjs', out / 'library/node/index.js', out / 'interop'])
        check('generated npm binary and error cases', json.loads(npm.stdout)['passed'], json.loads(npm.stdout))
        interop = execute('host-interoperability', [sys.executable, HERE / 'interop.py', 'verify', out])
        check('independent host interoperability', json.loads(interop.stdout)['passed'], json.loads(interop.stdout))
        report['milestones'] = {'componentAndNpm': {'status': 'passed'},
                                'nativeRustConsumer': {'status': 'pending'}}
        if (out / 'rust-guest').exists(): shutil.rmtree(out / 'rust-guest')
        execute('rust-guest-projection', [wisp, 'library', 'rust-guest', out / 'library', '--out', out / 'rust-guest'])
        consumer = execute('installed-consumers', [sys.executable, HERE / 'consumer_checks.py', out])
        check('installed npm and native Rust consumers', json.loads(consumer.stdout)['passed'],
              json.loads(consumer.stdout))
        report['milestones']['nativeRustConsumer']['status'] = 'passed'
        report['status'] = 'passed'
    except Exception as error:
        report['blockers'].append(str(error)); print(error, file=sys.stderr)
        if report.get('milestones', {}).get('nativeRustConsumer', {}).get('status') == 'pending':
            report['milestones']['nativeRustConsumer']['status'] = 'blocked'
    report['scope'] = 'Binary compression/decompression Component and generated npm/Rust libraries'
    report['limitations'] = ['Single standard frame only; no trailing bytes, skippable frames or concatenation.',
                            'No dictionary argument, streaming API or dictionary training.',
                            '8 MiB input/output, 9 MiB encoded frame and 64 MiB codec workspace limits.',
                            'Single-threaded; compression levels -5..19 with 0 selecting default 3.']
    report['artifacts'] = collect_artifacts(out)
    write_json(out / 'report.json', report)
    print('zstd: ' + report['status'] + '; report: ' + str(out / 'report.json'))
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__': raise SystemExit(main())
