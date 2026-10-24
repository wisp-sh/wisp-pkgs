#!/usr/bin/env python3
"""Fetch locked npm sources and compile markdown-it inside Wasmtime."""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import shutil
import sys
import tarfile
import tempfile
import urllib.request

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parents[1]
sys.path.insert(0, str(ROOT))
from package_support import artifact, digest, environment, native_guards, run, write_json


def unpack(payload: bytes, destination: Path) -> None:
    with tarfile.open(fileobj=io.BytesIO(payload), mode='r:gz') as archive:
        for member in archive:
            parts = PurePosixPath(member.name).parts
            if not parts or parts[0] != 'package' or '..' in parts or member.name.startswith('/'):
                raise ValueError(f'unsafe npm archive path: {member.name}')
            if len(parts) == 1:
                continue
            target = destination.joinpath(*parts[1:])
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.extractfile(member).read())
            else:
                raise ValueError(f'unsupported npm archive entry: {member.name}')


def sources(destination: Path, offline: bool) -> list[dict]:
    lock = json.loads((PACKAGE / 'package-lock.json').read_text())
    source = json.loads((PACKAGE / 'source.json').read_text())
    if digest(PACKAGE / 'package-lock.json') != source['lockSha256']:
        raise ValueError('package-lock.json differs from source.json')
    cache = ROOT / '.cache/npm'
    cache.mkdir(parents=True, exist_ok=True)
    fetched = []
    for name, spec in lock['packages'].items():
        if not name:
            continue
        parts = PurePosixPath(name).parts
        if not parts or parts[0] != 'node_modules' or '..' in parts or name.startswith('/'):
            raise ValueError(f'invalid locked package path: {name}')
        algorithm, expected = spec['integrity'].split('-', 1)
        if algorithm != 'sha512' or not spec['resolved'].startswith('https://registry.npmjs.org/'):
            raise ValueError(f'unsupported npm lock entry: {name}')
        cached = cache / (base64.b64decode(expected).hex() + '.tgz')
        if not cached.exists():
            if offline:
                raise ValueError(f'offline source cache missing: {name}')
            request = urllib.request.Request(spec['resolved'], headers={'User-Agent': 'wisp-pkgs/1'})
            payload = urllib.request.urlopen(request, timeout=60).read()
            if base64.b64encode(hashlib.sha512(payload).digest()).decode() != expected:
                raise ValueError(f'npm integrity mismatch: {name}')
            cached.write_bytes(payload)
        payload = cached.read_bytes()
        if base64.b64encode(hashlib.sha512(payload).digest()).decode() != expected:
            raise ValueError(f'npm cache integrity mismatch: {name}')
        unpack(payload, destination / name)
        fetched.append({'name': name, 'version': spec['version'], 'url': spec['resolved'],
                        'integrity': spec['integrity'], 'sha256': hashlib.sha256(payload).hexdigest()})
    return fetched


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT / 'out/markdown-it')
    parser.add_argument('--offline', action='store_true')
    parser.add_argument('--reuse-component', action='store_true',
                        help='repackage a previously compiled component after verifying its receipt and inputs')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = {'schemaVersion': 1, 'name': 'markdown-it', 'version': '15.0.3',
              'status': 'blocked', 'artifacts': [], 'tests': [], 'blockers': [],
              'fullyWasmHostedBuild': True}
    write_json(out / 'report.json', report)
    try:
        src = out / 'source'
        src.mkdir(exist_ok=True)
        report['sources'] = sources(src, args.offline)
        shutil.copyfile(PACKAGE / 'entry.ts', src / 'entry.ts')
        shutil.copyfile(PACKAGE / 'world.wit', src / 'world.wit')
        env, attempts = native_guards(out, environment())
        toolchains = Path(env['WISP_BUILDTOOLS_ROOT'])
        compiler = toolchains / 'javascript/compile.py'
        component = out / 'component.wasm'
        if args.reuse_component:
            receipt = json.loads((out / 'component.wasm.build.json').read_text())
            if digest(component) != receipt['output']['sha256']:
                raise ValueError('previous component checksum mismatch')
            if receipt['source']['sha256'] != digest(PACKAGE / 'entry.ts'):
                raise ValueError('wrapper changed; compile a fresh component')
            for item in receipt['bundleInputs']:
                if digest(Path(item['path'])) != item['sha256']:
                    raise ValueError('previous compiler input changed: ' + item['path'])
            if not any(item['sha256'] == digest(PACKAGE / 'world.wit') for item in receipt['wit']['files']):
                raise ValueError('WIT changed; compile a fresh component')
            report['reusedComponent'] = receipt['output']['sha256']
        else:
            run([sys.executable, compiler, src / 'entry.ts', '--module-root', src,
                 '--wit', src / 'world.wit', '--world', 'markdown', '--stub-wasi',
                 '--timeout', '300', '-o', component], out=out, label='compile', report=report,
                env=env, timeout=900)
        cases = [
            ('headings', 'render', '# Hello\n', '<h1>Hello</h1>\n'),
            ('unicode', 'render', 'Hello **世界** 🦀\n', '<p>Hello <strong>世界</strong> 🦀</p>\n'),
            ('inline', 'render-inline', '*hello* `code`', '<em>hello</em> <code>code</code>'),
            ('html-escaped', 'render', '<script>alert(1)</script>\n',
             '<p>&lt;script&gt;alert(1)&lt;/script&gt;</p>\n'),
            ('linkify', 'render-inline', 'https://example.com',
             '<a href="https://example.com">https://example.com</a>'),
            ('table', 'render', '| a | b |\n|---|---|\n| 1 | 2 |\n',
             '<table>\n<thead>\n<tr>\n<th>a</th>\n<th>b</th>\n</tr>\n</thead>\n<tbody>\n<tr>\n<td>1</td>\n<td>2</td>\n</tr>\n</tbody>\n</table>\n'),
        ]
        for name, function, source, expected in cases:
            expression = function + '(' + json.dumps(source, ensure_ascii=False) + ')'
            result = run([env['WISP_WASMTIME'], 'run', '-C', 'cache=y', '--invoke', expression,
                          component], out=out, label='smoke-' + name, report=report, env=env)
            actual = json.loads(result.stdout.strip())
            if actual != expected:
                raise ValueError(f'{name}: expected {expected!r}, got {actual!r}')
            report['tests'].append({'name': name, 'passed': True, 'expected': expected, 'actual': actual})
        receipt = json.loads((out / 'component.wasm.build.json').read_text())
        if not receipt['fullyWasmHostedBuild'] or not receipt['sourceCompilerWasmHosted']:
            raise ValueError('compiler receipt does not confirm Wasm build stages')
        if attempts.exists() and attempts.read_text():
            raise ValueError('native tools were invoked: ' + attempts.read_text())
        report['tests'].append({'name': 'native compilers and Node blocked', 'passed': True})
        notices = out / 'notices'
        for package in sorted((src / 'node_modules').iterdir()):
            for path in package.rglob('*'):
                if path.is_file() and path.name.upper().startswith(('LICENSE', 'COPYING', 'NOTICE')):
                    target = notices / (package.name + '-' + path.relative_to(package).as_posix().replace('/', '_'))
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, target)
        source_spec = json.loads((PACKAGE / 'source.json').read_text())
        for name, expected in source_spec['noticeFiles'].items():
            source = PACKAGE / 'notices' / name
            if digest(source) != expected:
                raise ValueError('runtime notice checksum mismatch: ' + name)
            shutil.copyfile(source, notices / name)
        for name in ('source.json', 'package-lock.json', 'README.md', 'entry.ts', 'world.wit'):
            shutil.copyfile(PACKAGE / name, out / name)
        notice_paths = [p.relative_to(out).as_posix() for p in sorted(notices.rglob('*')) if p.is_file()]
        # Wisp limits author notices to 16 files. Preserve each distinct text
        # once, with every original filename listed above it.
        groups = {}
        for name in notice_paths:
            payload = (out / name).read_bytes()
            group = groups.setdefault(hashlib.sha256(payload).hexdigest(), {'names': [], 'payload': payload})
            group['names'].append(name)
        combined = b''.join(('Files: ' + ', '.join(group['names']) + '\n\n').encode()
                            + group['payload'] + b'\n\n' for group in groups.values())
        if len(combined) > 256 * 1024:
            raise ValueError('combined notices exceed the Wisp per-file limit')
        (out / 'THIRD-PARTY-NOTICES.txt').write_bytes(combined)
        config = ('[package]\nname = "wisp:markdown-it"\nversion = "15.0.3"\n\n'
                  '[component]\npath = "component.wasm"\nsha256 = "' + digest(component) + '"\n\n'
                  '[metadata]\ndescription = "Markdown to HTML using upstream markdown-it"\n'
                  'license = "MIT"\nrepository = "https://github.com/markdown-it/markdown-it"\n'
                  'notice-files = ["THIRD-PARTY-NOTICES.txt"]\n')
        (out / 'wisp.toml').write_text(config)
        witdir = out / 'wit'
        witdir.mkdir(exist_ok=True)
        shutil.copyfile(PACKAGE / 'world.wit', witdir / 'world.wit')
        packaging_env = environment()
        if args.reuse_component and (out / 'library').exists():
            history = Path(tempfile.mkdtemp(prefix='.previous-library-', dir=out))
            (out / 'library').rename(history / 'library')
            report['previousLibrary'] = str((history / 'library').relative_to(out))
        run([packaging_env['WISP_CLI'], 'library', 'pack', out, '--out', out / 'library'],
            out=out, label='library-pack', report=report, env=packaging_env, timeout=900)
        run([packaging_env['WISP_CLI'], 'library', 'validate', out / 'library'],
            out=out, label='library-validate', report=report, env=packaging_env, timeout=900)
        shutil.copyfile(PACKAGE / 'check-library.mjs', out / 'check-library.mjs')
        run([packaging_env['WISP_NODE'], out / 'check-library.mjs'], out=out,
            label='node-package-smoke', report=report, env=packaging_env, timeout=120)
        report['tests'].append({'name': 'validated library release and Node consumer', 'passed': True,
                                'repeatedCalls': 100})
        for filename in ('node.tgz', 'rust.crate'):
            with tarfile.open(out / 'library' / filename) as archive:
                members = {member.name.rsplit('/notices/', 1)[-1]: member for member in archive
                           if '/notices/' in member.name and member.isfile()}
                leaf = 'THIRD-PARTY-NOTICES.txt'
                if leaf not in members or archive.extractfile(members[leaf]).read() != combined:
                    raise ValueError(f'{filename} missing or altered third-party notices')
        report['tests'].append({'name': 'standalone npm and Rust archive notices', 'passed': True})
        included = [component, out / 'component.wasm.wit', out / 'component.wasm.build.json',
                    out / 'wisp.toml', *[out / name for name in
                    ('source.json', 'package-lock.json', 'README.md', 'entry.ts', 'world.wit')],
                    witdir / 'world.wit', *[out / path for path in notice_paths]]
        included += [out / 'library' / name for name in
                     ('component.wasm', 'contract.wit', 'node.tgz', 'rust.crate', 'library-release.json')]
        included.append(out / 'THIRD-PARTY-NOTICES.txt')
        report['artifacts'] = [artifact(out, path) for path in included]
        report['status'] = 'passed'
        print('PASS markdown-it 15.0.3: six runtime cases, Wasm-only compilation')
    except Exception as error:
        report['blockers'].append({'stage': 'build-or-test', 'message': str(error)})
        print(str(error), file=sys.stderr)
    write_json(out / 'report.json', report)
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
