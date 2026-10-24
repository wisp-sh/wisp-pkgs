#!/usr/bin/env python3
"""Build pinned upstream gojq with the Wasmtime-hosted Go compiler and linker."""
from __future__ import annotations
import argparse
from functools import partial
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
import time
import tomllib
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from package_support import checkout_root, freeze_tool
LOCK = json.loads((HERE / 'source.json').read_text())


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def tool(variable, *candidates):
    override = os.environ.get(variable)
    if override and Path(override).is_file():
        return Path(override).resolve()
    for candidate in candidates:
        if Path(candidate).is_file():
            return Path(candidate).resolve()
    raise RuntimeError(f'{variable}: missing tool; checked {candidates}')


def run_command(name, command, *, out, report, input=None, expected=0, environment=None):
    command = list(map(str, command))
    log = out / 'logs' / f'{name}.log'
    record = {'name': name, 'argv': command}
    report['commands'].append(record)
    command_started = time.monotonic()
    result = subprocess.run(command, input=input, text=True, capture_output=True,
                            env=environment, timeout=600)
    record.update(exitCode=result.returncode, seconds=round(time.monotonic() - command_started, 3))
    log.write_text('$ ' + ' '.join(command) + '\n' + result.stdout + result.stderr)
    report['logs'].append(str(log.relative_to(out)))
    if result.returncode != expected:
        # CI retains its console log even when distribution packaging cannot run.
        # Keep the full output locally and bound the diagnostic printed by main.
        output = (result.stdout + result.stderr)[-8000:]
        raise RuntimeError(f'{name} exited {result.returncode}; see {log}\n{output}')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--offline', action='store_true')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    work = out / '.work'
    work.mkdir(exist_ok=True)
    temporary = work / 'tmp'
    temporary.mkdir(exist_ok=True)
    os.environ['TMPDIR'] = str(temporary)
    logs = out / 'logs'
    logs.mkdir(exist_ok=True)
    report = dict(schemaVersion=1, name='gojq', version=LOCK['version'], status='blocked',
                  artifacts=[], tests=[], blockers=[], commands=[], logs=[])
    started = time.monotonic()
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')

    run = partial(run_command, out=out, report=report)

    def artifact(path):
        report['artifacts'].append({'path': str(path.relative_to(out)), 'sha256': digest(path)})

    try:
        buildtools = Path(os.environ.get('WISP_BUILDTOOLS_ROOT', checkout_root('wisp-buildtools', 'vise-buildtools'))).resolve()
        vise = Path(os.environ.get('WISP_ROOT', os.environ.get('VISE_ROOT', checkout_root('wisp', 'vise')))).resolve()
        wasmtime = tool('WISP_WASMTIME', vise / '.tools/shared-hosts/wasmtime-49.0.1/wasmtime')
        cli = freeze_tool(tool('WISP_CLI', vise / 'target/debug/wisp'))
        report['packagingTool'] = {'path': str(cli), 'sha256': digest(cli)}
        toolchain = Path(os.environ.get('WISP_GO_TOOLCHAIN', buildtools / 'go/dist/go-toolchain-full-1.27.2')).resolve()
        manifest = tomllib.loads((toolchain / 'manifest.toml').read_text())
        if manifest['package']['version'] != '1.27.2':
            raise RuntimeError('gojq recipe requires the pinned Go 1.27.2 toolchain')
        adapter = buildtools / 'go/scripts/wasmbuild/go_adapter.py'
        if 'relative.parts[0] == "vendor"' not in adapter.read_text():
            patch = HERE / 'patches/go-vendored-modules.patch'
            run('check-vendor-patch', ['git', '-C', buildtools, 'apply', '--check', patch])
            run('apply-vendor-patch', ['git', '-C', buildtools, 'apply', patch])
        report['toolchain'] = {'version': '1.27.2', 'host': 'wasm32-wasip1',
                               'sha256': digest(toolchain / 'SHA256SUMS'),
                               'runtime': str(wasmtime), 'runtimeSha256': digest(wasmtime),
                               'nativeApplicationCompilation': False}
        cache = Path(os.environ.get('WISP_PKGS_CACHE', HERE / '.downloads')).resolve()
        cache.mkdir(parents=True, exist_ok=True)
        modules = {}
        notices = out / 'notices'
        notices.mkdir(exist_ok=True)
        shutil.copyfile(toolchain / 'LICENSE', notices / 'Go-LICENSE.txt')
        adapter_notice = HERE / 'notices/Wasmtime-LICENSE'
        if digest(adapter_notice) != '268872b9816f90fd8e85db5a28d33f8150ebb8dd016653fb39ef1f94f2686bc5':
            raise RuntimeError('Wasmtime adapter license checksum mismatch')
        shutil.copyfile(adapter_notice, notices / 'Wasmtime-LICENSE')
        for source in LOCK['sources']:
            archive = cache / source['archive']
            if not archive.exists():
                if args.offline:
                    raise RuntimeError(f'offline source cache missing: {archive}')
                temporary = archive.with_suffix('.partial')
                urllib.request.urlretrieve(source['url'], temporary)
                if digest(temporary) != source['sha256']:
                    temporary.unlink()
                    raise RuntimeError(f'source checksum mismatch: {source["url"]}')
                temporary.replace(archive)
            if digest(archive) != source['sha256']:
                raise RuntimeError(f'source checksum mismatch: {archive}')
            target = work / 'modules' / source['module']
            if target.exists(): shutil.rmtree(target)
            target.mkdir(parents=True)
            prefix = source['module'] + '@' + source['version'] + '/'
            with zipfile.ZipFile(archive) as archive_file:
                for entry in archive_file.infolist():
                    if not entry.filename.startswith(prefix):
                        raise RuntimeError('unexpected module archive prefix')
                    relative = PurePosixPath(entry.filename[len(prefix):])
                    if relative.is_absolute() or '..' in relative.parts:
                        raise RuntimeError('unsafe source archive path')
                    if entry.is_dir(): continue
                    path = target.joinpath(*relative.parts)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(archive_file.read(entry))
            modules[source['module']] = target
            for notice in target.iterdir():
                if notice.is_file() and notice.name.upper().startswith(('LICENSE', 'COPYING', 'NOTICE', 'PATENTS', 'COPYRIGHT')):
                    shutil.copyfile(notice, notices / (source['module'].replace('/', '_') + '-' + notice.name))
        shutil.copyfile(modules['github.com/itchyny/gojq'] / 'go.sum', out / 'upstream-go.sum')
        shutil.copyfile(HERE / 'source.json', out / 'source.json')
        for name, selected in [('cli', modules), ('library', {k:v for k,v in modules.items() if k in {
                'github.com/itchyny/gojq', 'github.com/itchyny/timefmt-go'}})]:
            project = work / name
            if project.exists(): shutil.rmtree(project)
            project.mkdir()
            shutil.copyfile(HERE / 'wrappers' / f'{name}.go', project / 'main.go')
            (project / 'go.mod').write_text(f'module wisp.local/gojq-{name}\n\ngo 1.27\n')
            for module, source in selected.items():
                shutil.copytree(source, project / 'vendor' / module)
        core = out / 'gojq.wasm'
        run('compile-cli', [sys.executable, buildtools / 'go/scripts/build.py',
            '--project', work / 'cli', '--toolchain', toolchain, '--wasmtime', wasmtime,
            '--output', core, '--cache', HERE / '.work/.wasmtime-cache',
            '--build-cache', HERE / '.work/.build-cache'])
        artifact(core)
        cli_cases = [
            ('map-reduce', '[.[] | . * .] | add', '[1,2,3,4]', 30),
            ('unicode', '.message | explode | length', '{"message":"hé世界"}', 4),
            ('regex', '[scan("[a-z]+")]', '"one 23 two"', ['one','two']),
            ('time-format', '0 | strftime("%Y-%m-%d")', 'null', '1970-01-01'),
            ('large-integer', '. + 1', '9007199254740993', 9007199254740994),
        ]
        for name, query, source, expected in cli_cases:
            result = run('cli-' + name, [wasmtime, 'run', core, '-c', query], input=source+'\n')
            actual = json.loads(result.stdout)
            if actual != expected: raise RuntimeError(f'{name}: {actual!r} != {expected!r}')
            report['tests'].append({'name':'cli-' + name, 'status':'passed', 'passed': True, 'output':actual})
        result = run('cli-parse-error', [wasmtime, 'run', core, '['], input='null\n', expected=3)
        if 'unexpected' not in result.stderr: raise RuntimeError('missing query parse error')
        report['tests'].append({'name':'cli-parse-error','status':'passed', 'passed': True,'exitCode':3})
        result = run('cli-runtime-error', [wasmtime, 'run', core, 'error("intentional")'], input='null\n', expected=5)
        if 'intentional' not in result.stderr: raise RuntimeError('missing runtime error')
        report['tests'].append({'name':'cli-runtime-error','status':'passed', 'passed': True,'exitCode':5})
        project = work / 'library'
        library_notices = ['github.com_itchyny_gojq-LICENSE', 'github.com_itchyny_timefmt-go-LICENSE', 'Wasmtime-LICENSE']
        for name in library_notices:
            shutil.copyfile(notices / name, project / name)
        config = ('[package]\nname = "wisp-pkgs:gojq"\nversion = "0.12.17"\n\n'
                  '[metadata]\ndescription = "gojq query interpreter"\nlicense = "MIT"\n'
                  'notice-files = ' + json.dumps(library_notices) + '\n\n'
                  '[build]\ncompiler = "go"\nproject = "."\n')
        (project / 'wisp.toml').write_text(config)
        release = out / 'library'
        if release.exists(): shutil.rmtree(release)
        environment = os.environ.copy()
        environment.update(WISP_GO_TOOLCHAIN=str(toolchain), WISP_WASMTIME=str(wasmtime),
            WISP_NODE=str(tool('WISP_NODE', vise / '.tools/build/node-v24.20.0-linux-x64/bin/node')),
            WISP_JCO=str(tool('WISP_JCO', vise / '.tools/library-js/node_modules/.bin/jco')),
            WISP_PREVIEW1_ADAPTER=str(tool('WISP_PREVIEW1_ADAPTER', vise / '.tools/build/wasi_snapshot_preview1.reactor.wasm')),
            WISP_WASM_TOOLS=str(tool('WISP_WASM_TOOLS', buildtools / 'wasm-tools/dist/wasm-tools.wasm')))
        run('build-library', [cli, 'build', project, '--out', release, '--cache', HERE / '.work/wisp-cache'], environment=environment)
        run('validate-library', [cli, 'library', 'validate', release], environment=environment)
        consumer = out / 'check-library.mjs'
        shutil.copyfile(HERE / 'wrappers/check-library.mjs', consumer)
        run('library-smoke', [environment['WISP_NODE'], consumer], environment=environment)
        report['tests'].append({'name':'library-consumer','status':'passed', 'passed': True,'cases':15})
        result = run('wasmtime-component', [wasmtime, 'run', '--invoke',
            'evaluate("[.[] | . * .] | add", "[1,2,3,4]")', release / 'component.wasm'])
        if json.loads(json.loads(result.stdout)) != {'values': [30]}:
            raise RuntimeError('Wasmtime Component returned incorrect query result')
        report['tests'].append({'name':'wasmtime-component','passed':True,'output':{'values':[30]}})
        for filename in ['node.tgz', 'rust.crate']:
            with tarfile.open(release / filename, 'r:gz') as archive:
                members = archive.getmembers()
                for notice in library_notices + ['Go-LICENSE.txt']:
                    matching = [entry for entry in members if entry.name.endswith('/notices/' + notice)]
                    if len(matching) != 1 or archive.extractfile(matching[0]).read() != (notices / notice).read_bytes():
                        raise RuntimeError(f'{filename} missing or incorrect notice: {notice}')
        report['tests'].append({'name':'standalone-archive-notices','passed':True})
        for filename in ['component.wasm', 'contract.wit', 'node.tgz', 'rust.crate', 'library-release.json', 'build/build.json']:
            artifact(release / filename)
        for path in sorted(notices.iterdir()): artifact(path)
        for path in [out/'source.json', out/'upstream-go.sum']: artifact(path)
        report['status'] = 'passed'
    except Exception as error:
        report['blockers'].append(str(error))
        print(str(error), file=sys.stderr)
    finally:
        report['seconds'] = round(time.monotonic() - started, 3)
        temporary_report = out / 'report.json.tmp'
        temporary_report.write_text(json.dumps(report, indent=2)+'\n')
        temporary_report.replace(out / 'report.json')
    return 0 if report['status'] == 'passed' else 1

if __name__ == '__main__':
    sys.exit(main())
