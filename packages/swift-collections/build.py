#!/usr/bin/env python3
"""Build a checksum-pinned upstream project with Wasmtime compiler guests."""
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
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--offline', action='store_true')
    parser.add_argument('--reuse-component', action='store_true', help='verify earlier receipt and rerun packaging/tests')
    args = parser.parse_args()
    spec = json.loads((HERE / 'source.json').read_text())
    name = spec['name']
    lang = {'zig-clap': 'zig', 'jsony': 'nim', 'swift-collections': 'swift'}[name]
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    report = dict(schemaVersion=1, name=name, version=spec['version'], status='blocked',
                  artifacts=[], tests=[], blockers=[], commands=[], fullyWasmHostedBuild=True)
    write_json(out / 'report.json', report)
    cache = ROOT / '.cache/round2' / name
    cache.mkdir(parents=True, exist_ok=True)
    env, attempts = native_guards(out, environment())
    if lang == 'swift':
        env.setdefault('WISP_SWIFT_HOST_BACKEND', 'streamed')
        if env['WISP_SWIFT_HOST_BACKEND'] == 'streamed':
            env.setdefault('WISP_SWIFT_SHARDS', str(ROOT / '.cache/swift-small/frontend-reviewed'))
    if lang == 'swift': env['WISP_SWIFT_COMPAT_CACHE'] = str(cache / 'compiler-compat')
    if attempts.exists() and attempts.read_text():
        saved = out / ('native-guard-prior-' + digest(attempts)[:12] + '.log')
        shutil.copyfile(attempts, saved)
    attempts.write_text('')
    # Cargo is used only as an offline archive packager, never to compile Rust.
    real_cargo = shutil.which('cargo')
    real_rustc = shutil.which('rustc')
    packaging_log = out / 'host-packaging.log'
    for tool_name, real_tool in [('cargo', real_cargo), ('rustc', real_rustc), ('npm', str(Path(env['WISP_NODE']).parent.parent / 'lib/node_modules/npm/bin/npm-cli.js'))]:
        guard = out / 'native-guards' / tool_name
        allowed = ([['package', '--offline', '--no-verify', '--allow-dirty', '--target-dir', 'target']]
                   if tool_name == 'cargo' else [['pack', '--json', '--ignore-scripts']] if tool_name == 'npm' else [['-vV'], ['-V'], ['--version']])
        program = [env['WISP_NODE'], real_tool] if tool_name == 'npm' else [real_tool]
        guard.write_text(f'#!{sys.executable}\nimport json, os, subprocess, sys\nfrom pathlib import Path\n'
                         f'allowed={allowed!r}\nprogram={program!r}\n'
                         f'root=Path({str(cache / ('library-' + str(os.getpid())) / ('node' if tool_name == 'npm' else 'rust'))!r})\n'
                         f'if sys.argv[1:] not in allowed or not Path.cwd().is_relative_to(root):\n'
                         f' with Path({str(attempts)!r}).open("a") as f: f.write({tool_name!r}+" "+repr(sys.argv[1:])+"\\n")\n'
                         f' raise SystemExit(97)\n'
                         f'with Path({str(packaging_log)!r}).open("a") as f: f.write(json.dumps([*program,*sys.argv[1:]])+"\\n")\n'
                         'raise SystemExit(subprocess.run([*program,*sys.argv[1:]]).returncode)\n')
        guard.chmod(0o755)
    env['RUSTC'] = str(out / 'native-guards/rustc')
    env['npm_config_offline'] = 'true'
    env['npm_config_audit'] = 'false'
    tools = Path(env['WISP_BUILDTOOLS_ROOT'])
    os.environ.update({k:v for k,v in env.items() if k.startswith('WISP_')})
    sys.path.insert(0, str(tools))
    import wasm_tools
    compiler_lock = None
    def execute(label, argv, heavy=False, timeout=1200):
        nonlocal compiler_lock
        argv = list(argv)
        if heavy and len(argv) > 1 and str(argv[0]) == env['WISP_WASMTIME'] and str(argv[1]) == 'run':
            argv[2:2] = ['-O', 'opt-level=0']
        if heavy:
            if compiler_lock is None:
                compiler_lock = (ROOT / '.cache/compiler-memory.lock').open('a')
                fcntl.flock(compiler_lock, fcntl.LOCK_EX)
            resource = {'diskFreeBytes': shutil.disk_usage(ROOT).free,
                        'memory': Path('/proc/meminfo').read_text()}
            write_json(out / ('resources-' + label + '.json'), resource)
            if label == 'compile' and lang == 'swift':
                available_kib = int(next(line.split()[1] for line in resource['memory'].splitlines() if line.startswith('MemAvailable:')))
                if env.get('WISP_SWIFT_HOST_BACKEND') == 'streamed':
                    if available_kib < 1792 * 1024:
                        raise RuntimeError(f'Streamed Swift requires 1.75 GiB MemAvailable, including 512 MiB headroom over the measured 1.22 GiB cold primary peak; observed {available_kib} KiB.')
                elif available_kib < 3 * 1024 * 1024:
                    raise RuntimeError(f'Swift compiler bootstrap needs at least 3 GiB MemAvailable after repeated 2.0-2.3 GiB OOM kills; observed {available_kib} KiB. See evidence/kernel-oom.log.')
            if resource['diskFreeBytes'] < 80 * 1024 * 1024:
                raise RuntimeError('less than 80 MiB free before ' + label)
        return run(argv, out=out, label=label, report=report, env=env, timeout=timeout)
    def test(label, condition, observed=None):
        report['tests'].append(dict(name=label, passed=bool(condition), observed=observed))
        write_json(out / 'report.json', report)
        if not condition: raise RuntimeError(label + ': ' + str(observed))
    try:
        archive = cache / spec['archive']
        if not archive.exists():
            if args.offline: raise RuntimeError('offline source archive missing: ' + str(archive))
            pending = archive.with_suffix('.download')
            urllib.request.urlretrieve(spec['url'], pending)
            if digest(pending) != spec['sha256']: raise RuntimeError('source checksum mismatch')
            pending.replace(archive)
        test('pinned official release archive checksum', digest(archive) == spec['sha256'], spec['sha256'])
        source_dir = cache / 'source'; source_dir.mkdir(exist_ok=True)
        with tarfile.open(archive) as tar: tar.extractall(source_dir, filter='data')
        upstream = next(source_dir.iterdir())
        project = cache / 'project'; project.mkdir(exist_ok=True)
        extension = {'zig':'zig', 'nim':'nim', 'swift':'swift'}[lang]
        wrapper = project / ('wrapper.' + extension)
        shutil.copyfile(HERE / wrapper.name, wrapper)
        if lang == 'zig':
            dest = project / 'upstream'
            shutil.copytree(upstream, dest, dirs_exist_ok=True)
            fixes = {'clap.zig': ('("a" ** 300)', "@as([300]u8, @splat('a'))"),
                     'clap/codepoint_counting_writer.zig': ('"blåhaj" ** 100', '@as([700]u8, @bitCast(@as([100][7]u8, @splat("blåhaj".*))))')}
            for relative, (old, new) in fixes.items():
                p = dest / relative; text = p.read_text()
                if text.count(old) != 1: raise RuntimeError('upstream compatibility patch context changed: ' + relative)
                p.write_text(text.replace(old, new))
            p = dest / 'clap.zig'
            text = p.read_text().replace('.capacity = slice.len,', '.capacity = slice.len,\n        .pointer_stability = .{},')
            p.write_text(text)
            inputs = [wrapper, *sorted(dest.rglob('*.zig'))]
        elif lang == 'nim':
            for p in (upstream / 'src').iterdir():
                dest = project / p.name
                if p.is_dir(): shutil.copytree(p, dest, dirs_exist_ok=True)
                else: shutil.copyfile(p, dest)
            inputs = [wrapper, *sorted(project.rglob('jsony*.nim')), *sorted((project / 'jsony').rglob('*.nim'))]
        else:
            inputs = [wrapper]
            # These are complete upstream targets, including checked-in generated files.
            for module in ['InternalCollectionsUtilities', 'DequeModule', 'OrderedCollections']:
                inputs.extend(sorted((upstream / 'Sources' / module).rglob('*.swift')))
        licenses = out / 'licenses'; licenses.mkdir(exist_ok=True)
        upstream_license = next(p for p in [upstream / 'LICENSE', upstream / 'LICENSE.txt', upstream / 'LICENSE.md'] if p.is_file())
        shutil.copyfile(upstream_license, licenses / (name + '.txt'))
        runtime_notices = tools / lang / ('dist/licenses' if lang != 'zig' else 'licenses')
        if runtime_notices.is_dir():
            for p in runtime_notices.rglob('*'):
                if p.is_file(): shutil.copyfile(p, licenses / (lang + '-' + str(p.relative_to(runtime_notices)).replace('/', '__')))
        if lang == 'zig': shutil.copyfile(tools / 'zig/dist/LICENSE.zig', licenses / 'Zig.txt')
        sdk_notices = tools / 'llvm/licenses/sdk'
        if sdk_notices.is_dir() and lang != 'zig':
            for p in sdk_notices.rglob('*'):
                if p.is_file() and p.name != 'receipts.json': shutil.copyfile(p, licenses / ('wasi-sdk-' + str(p.relative_to(sdk_notices)).replace('/', '__')))
        extra_notices = HERE / 'bootstrap-notices'
        if extra_notices.is_dir():
            for p in extra_notices.iterdir():
                if p.is_file(): shutil.copyfile(p, licenses / p.name)
        adapter_notice = tools / 'wasm-tools/dist/licenses/Wasmtime-LICENSE'
        if adapter_notice.exists(): shutil.copyfile(adapter_notice, licenses / 'Wasmtime-LICENSE')
        # Wisp limits notice-file count. Preserve every source byte in one
        # readable bundle, with per-input SHA-256 and byte length headers.
        notice_files = [p for p in sorted(licenses.iterdir()) if p.is_file() and p.name != 'upstream-and-runtime-notices.txt']
        if len(notice_files) > 16 or (licenses / 'upstream-and-runtime-notices.txt').exists():
            originals = out / 'license-inputs'; originals.mkdir(exist_ok=True)
            bundle = bytearray()
            for notice in notice_files:
                data = notice.read_bytes()
                bundle += ('===== ' + notice.name + ' | sha256=' + digest(notice) + ' | bytes=' + str(len(data)) + ' =====\n').encode() + data + b'\n'
                shutil.copyfile(notice, originals / notice.name)
                notice.unlink()
            (licenses / 'upstream-and-runtime-notices.txt').write_bytes(bundle)
        for p in ['source.json', 'package.wit', 'README.md', 'compiler.patch', 'compiler-bootstrap.json', 'upstream.patch', wrapper.name]:
            if (HERE / p).exists(): shutil.copyfile(HERE / p, out / p)
        if lang == 'zig':
            dependency = json.loads((HERE / 'compiler-bootstrap.json').read_text())
            test('explicit backend dependency pin', digest(Path(env['WISP_CLANG'])) == dependency['compilerSha256'], dependency['compilerSha256'])
        (out / 'wit').mkdir(exist_ok=True)
        shutil.copyfile(HERE / 'package.wit', out / 'wit/package.wit')
        receipt = dict(schemaVersion=1, source=spec, fullyWasmHostedBuild=True,
                       compilerVersion=json.loads((tools / lang / 'dist/manifest.json').read_text()).get('version', {'zig':'0.17.0','nim':'2.2.12'}.get(lang)),
                       compilerManifestSha256=digest(tools / lang / 'dist/manifest.json'),
                       compilerRunner={'path':str(tools / lang / 'compile.py'), 'sha256':digest(tools / lang / 'compile.py')},
                       compilerPatchSha256=digest(HERE / 'compiler.patch'),
                       recipeInputs={p.name:digest(p) for p in sorted(HERE.iterdir()) if p.is_file() and p.name != 'build.py' and p.suffix in {'.py', '.wit', '.patch', '.nim', '.zig', '.swift'}},
                       sources=[dict(path=str(p), sha256=digest(p), bytes=p.stat().st_size) for p in inputs],
                       compilerLock=str(ROOT / '.cache/compiler-memory.lock'),
                       target='wasm32-freestanding' if lang == 'zig' else 'wasm32-wasip1',
                       nativeApplicationCompilers=False)
        shutil.copyfile(tools / lang / 'dist/manifest.json', out / 'compiler-manifest.json')
        write_json(out / 'build-inputs.json', receipt)
        if args.reuse_component:
            previous = json.loads((out / 'compiler-receipt.json').read_text())
            test('reused component matches receipt', digest(out / 'component.wasm') == previous['componentSha256'])
            test('reused source and compiler inputs unchanged', previous['sources'] == receipt['sources'] and previous['compilerRunner'] == receipt['compilerRunner'] and {k:v for k,v in previous.get('recipeInputs',{}).items() if k != 'build.py'} == receipt['recipeInputs'])
            receipt = previous
        else:
            work = cache / 'work'; work.mkdir(exist_ok=True)
            candidate = work / ('component.wasm' if lang == 'swift' else 'core.wasm')
            # The runner refuses existing paths. Only these private candidates are removed.
            for suffix in ['', '.build.json', '.wit']:
                Path(str(candidate) + suffix).unlink(missing_ok=True)
            argv = [sys.executable, tools / lang / 'compile.py']
            if lang == 'zig':
                argv += [wrapper, '--memory-runtime', '--clang-sha256', json.loads((HERE / 'compiler-bootstrap.json').read_text())['compilerSha256'], '--project-root', project, '--emit-c', work / 'module.c', '-O0', '-o', candidate]
            elif lang == 'nim':
                argv += [wrapper, '--project-root', project, '--work-dir', work / 'nim', '--export', 'cabi_realloc', '--export', 'cabi_realloc_adapter', '--export', 'roundtrip', '--export', 'typed_roundtrip', '-o', candidate]
            else:
                argv = [sys.executable, HERE / 'compile_modules.py', '--source', upstream, '--work', work / 'swift-modules', '--wrapper', wrapper, '--wit', HERE / 'package.wit', '-o', candidate]
            execute('compile', argv, heavy=True, timeout=2400)
            if lang == 'swift':
                shutil.copyfile(candidate, out / 'component.wasm')
                shutil.copyfile(work / 'swift-modules/module-build.json', out / 'swift-module-build.json')
                shutil.copyfile(Path(str(candidate) + '.build.json'), out / 'hosted-build.json')
            else:
                shutil.copyfile(candidate, out / 'core.wasm')
                if lang == 'zig':
                    shutil.copyfile(work / 'module.c', out / 'generated.c')
                    shutil.copyfile(work / 'module.zig.h', out / 'generated.zig.h')
                else:
                    generated = out / 'generated'; generated.mkdir(exist_ok=True)
                    for p in (work / 'nim/nimcache').glob('*.c'): shutil.copyfile(p, generated / p.name)
                    shutil.copyfile(work / 'nim/backend.json', out / 'backend.json')
                execute('validate-core', wasm_tools.command('validate', out / 'core.wasm'), heavy=True)
                execute('embed', wasm_tools.command('component', 'embed', HERE / 'package.wit', out / 'core.wasm', '-o', out / 'embedded.wasm'), heavy=True)
                extra = ['--adapt', 'wasi_snapshot_preview1=' + env['WISP_PREVIEW1_ADAPTER']] if lang == 'nim' else []
                argv = wasm_tools.command('component', 'new', out / 'embedded.wasm', '-o', out / 'component.wasm', *extra)
                execute('component', argv, heavy=True)
            receipt['compilerRunner']['sha256'] = digest(tools / lang / 'compile.py')
            receipt['compilerPatchSha256'] = digest(HERE / 'compiler.patch')
            shutil.copyfile(HERE / 'compiler.patch', out / 'compiler.patch')
            receipt['commands'] = list(report['commands'])
            receipt['componentSha256'] = digest(out / 'component.wasm')
            receipt['generatedInputs'] = [artifact(out,p) for p in sorted(out.rglob('*')) if p.is_file() and (p.parent.name == 'generated' or p.name in ['generated.c','backend.json','hosted-build.json'])]
            write_json(out / 'compiler-receipt.json', receipt)
        execute('validate-component', wasm_tools.command('validate', out / 'component.wasm'), heavy=True)
        expression = {'zig-clap': 'parse(["-vv", "--count=-42", "世界"])', 'jsony': 'typed-roundtrip("{\\\"name\\\":\\\"世界\\\",\\\"values\\\":[20,22],\\\"enabled\\\":true}")', 'swift-collections': 'copy-check(42)'}[name]
        probe = execute('component-runtime', [env['WISP_WASMTIME'], 'run', '-C', 'cache=y', '--invoke', expression, out / 'component.wasm'])
        test('Wasmtime public API runtime probe', probe.returncode == 0 and (probe.stdout.strip() == '1' if lang == 'swift' else '世界' in probe.stdout), probe.stdout.strip())
        notices = [str(p.relative_to(out)) for p in sorted(licenses.iterdir()) if p.is_file()]
        (out / 'wisp.toml').write_text('[package]\nname = "wisp:' + name + '"\nversion = "' + spec['version'] + '"\n\n[component]\npath = "component.wasm"\nsha256 = "' + digest(out / 'component.wasm') + '"\n\n[metadata]\nlicense = "' + ('Apache-2.0 WITH Swift-exception' if lang=='swift' else 'MIT') + '"\nrepository = ' + json.dumps(spec['repository']) + '\nnotice-files = ' + json.dumps(notices) + '\n')
        execute('wisp-inspect', [env['WISP_CLI'], 'inspect', out / 'component.wasm'])
        pending_library = cache / ('library-' + str(os.getpid()))
        execute('wisp-library-pack', [env['WISP_CLI'], 'library', 'pack', out, '--out', pending_library], heavy=True)
        if (out / 'library').exists(): (out / 'library').rename(cache / ('library-prior-' + str(os.getpid())))
        pending_library.rename(out / 'library')
        execute('wisp-library-validate', [env['WISP_CLI'], 'library', 'validate', out / 'library'], heavy=True)
        result = execute('api-tests', [env['WISP_NODE'], HERE / 'smoke.mjs', out / 'library/node/index.js'])
        observed = json.loads(result.stdout)
        test('caller supplied API, Unicode/errors and repeated calls' if lang!='swift' else 'stateful collections against independent array/map model', observed['passed'], observed)
        test('no native compiler fallback', attempts.read_text() == '', attempts.read_text())
        test('frozen Wisp CLI', digest(Path(env['WISP_CLI'])) in Path(env['WISP_CLI']).name, str(env['WISP_CLI']))
        for filename in ['node.tgz', 'rust.crate']:
            with tarfile.open(out / 'library' / filename) as t:
                for notice in licenses.iterdir():
                    members = [m for m in t.getmembers() if m.name.endswith('/notices/' + notice.name)]
                    test(filename + ' notice ' + notice.name, len(members)==1 and t.extractfile(members[0]).read()==notice.read_bytes())
        report['status'] = 'passed'
    except Exception as error:
        report['blockers'].append(str(error)); print(error, file=sys.stderr)
    finally:
        if compiler_lock is not None: compiler_lock.close()
        if lang == 'swift' and (cache / 'work/swift-modules/module-build.json').is_file(): shutil.copyfile(cache / 'work/swift-modules/module-build.json', out / 'swift-module-build.json')
        for filename in ['README.md', 'compiler.patch', 'compiler-changes.json', 'upstream.patch', 'integration-notes.json']:
            if (HERE / filename).is_file(): shutil.copyfile(HERE / filename, out / filename)
        if (HERE / 'evidence').is_dir():
            shutil.copytree(HERE / 'evidence', out / 'evidence', dirs_exist_ok=True)
        if lang == 'swift':
            succeeded = report['status'] == 'passed'
            runtime_passed = any(t['name'] == 'Wasmtime public API runtime probe' and t['passed'] for t in report['tests'])
            api_passed = any(t['name'] == 'stateful collections against independent array/map model' and t['passed'] for t in report['tests'])
            built = succeeded or any(c['log'] == 'logs/compile.log' and c['exitCode'] == 0 for c in report['commands']) or any(t['name'] == 'reused source and compiler inputs unchanged' and t['passed'] for t in report['tests'])
            bootstrap_scope = ('Locked offline Rust tool transforms exact compiler images only; no native Swift application compilation.'
                               if env.get('WISP_SWIFT_HOST_BACKEND') == 'streamed' else
                               'Pinned Binaryen 133 compiler-artifact transforms only; no native Swift application compilation.')
            report.update(upstreamRuntimeMilestone=runtime_passed or api_passed, publicApiValidated=api_passed,
                          applicationBuildCompleted=built, fullyWasmHostedBuild=built,
                          applicationCompilerPolicy='Wasmtime-hosted application compiler and linker guests only.',
                          nativeBootstrapScope=bootstrap_scope)
            if not api_passed:
                api_failed = any(c['log'] == 'logs/api-tests.log' and c['exitCode'] != 0 for c in report['commands'])
                report['tests'].append(dict(name='upstream Collections public runtime API', passed=False,
                                            status='failed' if api_failed else 'not-run',
                                            reason=report['blockers'][-1] if report['blockers'] else 'No successful public API validation.'))
            if archive.is_file() and digest(archive) == spec['sha256']:
                (out / 'source').mkdir(exist_ok=True)
                shutil.copyfile(archive, out / 'source' / archive.name)
        report['artifacts'] = [artifact(out,p) for p in sorted(out.rglob('*')) if p.is_file() and p.name!='report.json' and ('native-guards' not in p.parts or p.name == 'attempts.log')]
        write_json(out / 'report.json', report)
        print(name + ': ' + report['status'] + '; ' + str(out / 'report.json'))
    return 0 if report['status']=='passed' else 1

if __name__ == '__main__': raise SystemExit(main())
