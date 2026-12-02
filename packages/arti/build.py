#!/usr/bin/env python3
"""Build Arti milestones using Wasm rustc and the pinned WASI SDK."""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib
import urllib.request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from package_support import checkout_root
LOCK = json.loads((HERE / 'source.json').read_text())
APPLICATION_TARGET = 'wasm32-wasip3'
RING_C_SOURCES = (
    'crypto/curve25519/curve25519.c',
    'crypto/fipsmodule/aes/aes_nohw.c',
    'crypto/fipsmodule/bn/montgomery.c',
    'crypto/fipsmodule/bn/montgomery_inv.c',
    'crypto/fipsmodule/ec/ecp_nistz.c',
    'crypto/fipsmodule/ec/gfp_p256.c',
    'crypto/fipsmodule/ec/gfp_p384.c',
    'crypto/fipsmodule/ec/p256.c',
    'crypto/limbs/limbs.c',
    'crypto/mem.c',
    'crypto/poly1305/poly1305.c',
)

def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def write(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    temporary.replace(path)

def registry_packages(milestone):
    path = HERE / milestone / 'Cargo.lock'
    if digest(path) != LOCK['milestones'][milestone]['lockSha256']:
        raise RuntimeError(f'{milestone}: Cargo.lock differs from source.json')
    return [p for p in tomllib.loads(path.read_text())['package'] if 'source' in p]

def fetch(crate, offline):
    cache = HERE / 'cache' / 'archives'
    cache.mkdir(parents=True, exist_ok=True)
    filename = crate['filename'] if 'filename' in crate else f"{crate['name']}-{crate['version']}.crate"
    target = cache / filename
    if target.exists():
        if digest(target) != crate['sha256']:
            raise RuntimeError(f'archive checksum mismatch: {target}')
        return target
    # Cargo's verified registry downloads are usable as an archive cache too.
    cargo_home = Path(os.environ.get('CARGO_HOME', Path.home() / '.cargo'))
    for local in (cargo_home / 'registry/cache').glob('*/' + target.name):
        if digest(local) == crate['sha256']:
            shutil.copyfile(local, target)
            return target
    if offline:
        raise RuntimeError(f'offline archive cache missing: {target.name}')
    temporary = target.with_suffix('.download')
    try:
        request = urllib.request.Request(crate['url'], headers={'User-Agent': 'wisp-pkgs/1'})
        with urllib.request.urlopen(request, timeout=90) as source, temporary.open('wb') as output:
            shutil.copyfileobj(source, output)
        if digest(temporary) != crate['sha256']:
            raise RuntimeError(f'archive checksum mismatch: {crate["url"]}')
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return target

def vendor(milestone, offline):
    packages = registry_packages(milestone)
    by_id = {(p['name'], p['version']): p for p in LOCK['crates']}
    crates = [by_id[p['name'], p['version']] for p in packages]
    with ThreadPoolExecutor(max_workers=4) as workers:
        archives = list(workers.map(lambda crate: fetch(crate, offline), crates))
    root = HERE / 'cache' / (milestone + '-verified-vendor')
    root.mkdir(parents=True, exist_ok=True)
    for crate, archive in zip(crates, archives):
        directory = root / f"{crate['name']}-{crate['version']}"
        expected_prefix = directory.name + '/'
        replacements = [patch for patch in LOCK.get('cratePatches', [])
                        if (patch['name'], patch['version']) == (crate['name'], crate['version'])
                        and milestone in patch.get('milestones', ['socks', 'client'])]
        with tarfile.open(archive) as source:
            for member in source.getmembers():
                if not member.name.startswith(expected_prefix) or '..' in Path(member.name).parts or not (member.isfile() or member.isdir()):
                    raise RuntimeError(f'unsafe archive member: {member.name}')
            original = {member.name[len(expected_prefix):]: hashlib.sha256(source.extractfile(member).read()).hexdigest()
                        for member in source.getmembers() if member.isfile()}
            expected = dict(original)
            patched_files = {}
            for patch in replacements:
                path = patch['file']
                if original.get(path) != patch['originalSha256']:
                    raise RuntimeError('source patch checksum mismatch for input: ' + path)
                if 'replacement' in patch:
                    replacement = (HERE / patch['replacement']).read_bytes()
                else:
                    content = source.extractfile(expected_prefix + path).read().decode()
                    for edit in patch['edits']:
                        content = content.replace(edit['from'], edit['to'])
                    replacement = content.encode()
                if hashlib.sha256(replacement).hexdigest() != patch['sha256']:
                    raise RuntimeError('source patch checksum mismatch for output: ' + path)
                patched_files[path] = replacement
                expected[path] = patch['sha256']
            if directory.exists():
                actual = {str(p.relative_to(directory)): digest(p) for p in directory.rglob('*')
                          if p.is_file() and p.name != '.cargo-checksum.json'}
                if actual not in (original, expected) or any(p.is_symlink() for p in directory.rglob('*')):
                    raise RuntimeError(f'vendor differs from pinned archive and declared patches: {directory}')
            else:
                source.extractall(root, filter='data')
            for path, replacement in patched_files.items():
                (directory / path).write_bytes(replacement)
        checksums = {str(p.relative_to(directory)): digest(p) for p in directory.rglob('*') if p.is_file() and p != directory / '.cargo-checksum.json'}
        write(directory / '.cargo-checksum.json', {'files': checksums, 'package': crate['sha256']})
    return root

def build_static_archive(command, sdk, archive, sources, flags, name):
    clang, ar = (sdk / 'bin' / tool for tool in ('clang', 'llvm-ar'))
    sysroot = sdk / 'share/wasi-sysroot'
    if not clang.is_file() or not ar.is_file() or not sysroot.is_dir():
        raise RuntimeError('WASI SDK is missing; provision the pinned Rust buildtools dependencies')
    archive.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f'.{name}-', dir=archive.parent) as directory:
        objects = []
        for source in sources:
            obj = Path(directory) / (source.stem + '.o')
            label = f'{name}-compile-{source.stem}'
            result = command(label, [clang, '--target=' + APPLICATION_TARGET, '--sysroot=' + str(sysroot),
                                     *flags, '-c', source, '-o', obj])
            if result.returncode:
                raise RuntimeError(f'{name} WASI compilation failed; see logs/{label}.stderr')
            objects.append(obj)
        output = Path(directory) / archive.name
        result = command(f'{name}-archive', [ar, 'rcsD', output, *objects])
        if result.returncode:
            raise RuntimeError(f'{name} archive creation failed; see logs/{name}-archive.stderr')
        output.replace(archive)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=HERE.parent.parent / 'build' / 'arti')
    parser.add_argument('--offline', action='store_true')
    parser.add_argument('--collect-existing', action='store_true', help='collect completed runner builds without restarting compilation')
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = {'schemaVersion': 1, 'name': 'arti', 'version': LOCK['version'], 'status': 'blocked',
              'scope': 'Arti client port, with tor-socksproto execution milestone',
              'artifacts': [], 'tests': [], 'blockers': [{'stage': 'build-incomplete', 'message': 'Compilation and runtime verification have not finished; no Tor bootstrap or connection is claimed.'}], 'commands': [], 'milestones': {}}
    logs = out / 'logs'
    logs.mkdir(exist_ok=True)
    write(out / 'report.json', report)
    def command(label, argv, timeout=1800):
        started = time.monotonic()
        try:
            process = subprocess.run([str(a) for a in argv], cwd=HERE, text=True, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired as error:
            def decoded(value):
                return value.decode(errors='replace') if isinstance(value, bytes) else value or ''
            process = subprocess.CompletedProcess(argv, 124, decoded(error.stdout), decoded(error.stderr) + f'\nTimed out after {timeout} seconds')
        stdout, stderr = logs / (label + '.stdout'), logs / (label + '.stderr')
        stdout.write_text(process.stdout)
        stderr.write_text(process.stderr)
        report['commands'].append({'argv': [str(a) for a in argv], 'cwd': str(HERE), 'exitCode': process.returncode,
                                   'durationSeconds': round(time.monotonic() - started, 2),
                                   'stdout': str(stdout.relative_to(out)), 'stderr': str(stderr.relative_to(out))})
        write(out / 'report.json', report)
        return process
    try:
        tools = Path(os.environ.get('WISP_BUILDTOOLS_ROOT', checkout_root('wisp-buildtools', 'vise-buildtools')))
        compiler = Path(os.environ.get('WISP_RUST', tools / 'rust/dist/compiler'))
        runner = compiler / 'scripts/runner.py'
        configured = os.environ.get('WISP_RUST_WASMTIME', '')
        runtime = Path(configured) if configured and Path(configured).is_file() else tools.parent / 'vise/.tools/shared-hosts/vise-wasmtime-49.0.1/wasmtime'
        if not runner.is_file() or not runtime.is_file():
            raise RuntimeError('Rust runner or WASIp3 Wasmtime host missing; source the buildtools environment')
        compatibility = LOCK.get('runnerCompatibility', {})
        if digest(runner) != compatibility['upstreamSha256']:
            raise RuntimeError('installed Rust runner differs from the pinned Preview 3 runner')
        for patch in compatibility.get('patches', []):
            if digest(HERE / patch['path']) != patch['sha256']:
                raise RuntimeError('Rust runner patch checksum mismatch')
        toolchain = json.loads((compiler / 'toolchain.json').read_text())
        if toolchain.get('rustVersion') != '1.99.1':
            raise RuntimeError('This recipe is tested with Rust 1.99.1; configured toolchain differs')
        report['toolchain'] = {'rustVersion': toolchain['rustVersion'], 'compilerHost': toolchain['compilerHost'],
                               'applicationTarget': APPLICATION_TARGET, 'compilerSha256': toolchain['compiler']['moduleSha256'],
                               'wasmtime': str(runtime)}
        # Keep the official CLI release archive as the pinned source record,
        # even though the first executable milestone is an upstream subcrate.
        for record in [LOCK['cliSource'], *([LOCK['repositoryArchive']] if 'repositoryArchive' in LOCK else [])]:
            archive = fetch(record, args.offline)
            source_archive = out / archive.name
            shutil.copyfile(archive, source_archive)
            report['artifacts'].append({'path': source_archive.name, 'sha256': digest(source_archive)})
        for notice in LOCK.get('licenses', []):
            source = HERE / notice['path']
            if digest(source) != notice['sha256']:
                raise RuntimeError('upstream license checksum mismatch: ' + notice['path'])
            destination = out / notice['path']
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
        rust_notices = out / 'licenses' / 'rust'
        rust_notices.mkdir(parents=True, exist_ok=True)
        for source in (compiler / 'licenses').iterdir():
            if source.is_file():
                shutil.copyfile(source, rust_notices / source.name)
        checks = command('runner-compatibility', [sys.executable, '-m', 'unittest', 'discover', '-s', HERE / 'tests', '-p', 'test_*.py'])
        report['tests'].append({'name': 'rust-runner-compatibility', 'passed': checks.returncode == 0,
                                'stdout': 'logs/runner-compatibility.stdout', 'stderr': 'logs/runner-compatibility.stderr'})
        if checks.returncode:
            raise RuntimeError('Rust runner compatibility checks failed')
        # Both builds are attempted even if the SOCKS milestone fails.
        for milestone in ['socks', 'client']:
            print(f'arti: fetching and building {milestone}', flush=True)
            vendored = vendor(milestone, args.offline)
            build = out / (milestone + '-build')
            notices = out / 'licenses' / milestone
            notices.mkdir(parents=True, exist_ok=True)
            for package in vendored.iterdir():
                for file in package.rglob('*'):
                    if file.is_file() and any(file.name.upper().startswith(p) for p in ['LICENSE', 'COPYING', 'NOTICE']):
                        destination = notices / package.name / file.relative_to(package)
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(file, destination)
            argv = [sys.executable, '-I', runner, 'build', '--manifest-path', HERE / milestone / 'Cargo.toml',
                             '--target', APPLICATION_TARGET,
                             '--out-dir', build, '--offline', '--vendor-dir', vendored, '--wasmtime', runtime,
                             '--report', build / 'report.json', '--timeout', '1800']
            if milestone == 'client':
                crates = registry_packages('client')
                sqlite_package, = (crate for crate in crates if crate['name'] == 'libsqlite3-sys')
                ring_package, = (crate for crate in crates if crate['name'] == 'ring')
                sqlite = vendored / f"libsqlite3-sys-{sqlite_package['version']}"
                ring = vendored / f"ring-{ring_package['version']}"
                ring_links = tomllib.loads((ring / 'Cargo.toml').read_text())['package']['links']
                libraries = {'sqlite3': out / 'native/libsqlite3.a',
                             ring_links: out / 'native' / f'lib{ring_links}.a'}
                if not args.collect_existing:
                    sdk = Path(os.environ.get('WISP_WASI_SDK', tools / 'clang/.toolchains/wasi-sdk-34.0-x86_64-linux'))
                    build_static_archive(command, sdk, libraries['sqlite3'], [sqlite / 'sqlite3/sqlite3.c'],
                                         ['-O1', '-DSQLITE_THREADSAFE=0', '-DSQLITE_OMIT_LOAD_EXTENSION',
                                          '-DSQLITE_OMIT_WAL'], 'sqlite')
                    build_static_archive(command, sdk, libraries[ring_links], [ring / path for path in RING_C_SOURCES],
                                         ['-O2', '-fvisibility=hidden', '-DNDEBUG', '-nostdlibinc',
                                          '-DRING_CORE_NOSTDLIBINC=1', '-I' + str(ring / 'include'),
                                          '-I' + str(ring / 'pregenerated')], 'ring')
                argv.extend(['--cfg', 'tokio_unstable'])
                for archive in libraries.values():
                    argv.extend(['--static-library', archive])
            if args.collect_existing:
                receipt = json.loads((build / 'report.json').read_text())
                if (receipt['compiler']['sha256'] != toolchain['compiler']['moduleSha256']
                        or receipt['manifestPath'] != str(HERE / milestone / 'Cargo.toml')
                        or receipt['target'] != APPLICATION_TARGET):
                    raise RuntimeError('existing receipt identity differs from this build')
                artifact_record = receipt.get('artifact')
                complete = (artifact_record and Path(artifact_record['path']).is_file()
                            and digest(artifact_record['path']) == artifact_record['sha256'])
                if complete and milestone == 'client':
                    linked = receipt.get('staticLibraries', {})
                    for name, archive in libraries.items():
                        if not archive.is_file() or name not in linked or digest(archive) != linked[name]['sha256']:
                            raise RuntimeError(f'existing client receipt differs from the {name} archive')
                stderr = (logs / (milestone + '-build.stderr')).read_text()
                result = subprocess.CompletedProcess(argv, 0 if complete else 2, '', stderr)
                report['commands'].append({'argv': [str(a) for a in argv], 'collectedExisting': True,
                    'exitCode': result.returncode, 'stdout': f'logs/{milestone}-build.stdout',
                    'stderr': f'logs/{milestone}-build.stderr', 'receipt': f'{milestone}-build/report.json'})
            else:
                if (build / 'resume-state.json').is_file():
                    argv.append('--resume')
                memory_lock = Path(os.environ.get('WISP_COMPILER_MEMORY_LOCK', HERE.parent.parent / '.cache/compiler-memory.lock'))
                memory_lock.parent.mkdir(parents=True, exist_ok=True)
                result = command(milestone + '-build', ['flock', memory_lock, *argv], timeout=14400)
            entry = {'status': 'blocked', 'buildExitCode': result.returncode,
                     'buildReport': str((build / 'report.json').relative_to(out))}
            report['milestones'][milestone] = entry
            report['tests'].append({'name': milestone + '-compilation', 'passed': result.returncode == 0, 'buildReport': entry['buildReport']})
            write(out / 'report.json', report)
            if result.returncode:
                error = result.stderr.strip() or 'Build incomplete: no verified application artifact was produced.'
                report['blockers'].append({'stage': milestone + '-build', 'message': error})
                continue
            artifact = out / ('arti-socksproto.wasm' if milestone == 'socks' else 'arti-client.wasm')
            shutil.copyfile(build / 'app.wasm', artifact)
            report['artifacts'].append({'path': artifact.name, 'sha256': digest(artifact)})
            # Client execution requires network/storage integration and must remain
            # visible as a separate stage. Never claim bootstrap from compilation.
            argv = [runtime, 'run', '-Sp3=y', '-Ccache=y', '-Oopt-level=0']
            if milestone == 'client':
                home = out / 'wasi-home'
                home.mkdir(mode=0o700, exist_ok=True)
                argv.extend(['-Sinherit-network=y', '-Sallow-ip-name-lookup=y', '--dir', f'{home}::/',
                             '--env', 'HOME=/'])
            argv.append(artifact)
            test = command(milestone + '-run', argv, timeout=120)
            expected = 'truncated input passed' if milestone == 'socks' else 'Tor bootstrap and connection passed'
            passed = test.returncode == 0 and expected in test.stdout
            report['tests'].append({'name': milestone + '-execution', 'status': 'passed' if passed else 'failed', 'passed': passed, 'exitCode': test.returncode,
                                    'stdout': f'logs/{milestone}-run.stdout', 'stderr': f'logs/{milestone}-run.stderr'})
            entry['status'] = 'passed' if passed else 'blocked'
            if milestone == 'socks' and passed:
                for label, argument, expected_code, expected_output in [
                    ('decode', '050100050100030b6578616d706c652e636f6d0050', 0, 'host=example.com port=80'),
                    ('decode-ipv4', '050100050100017f0000010050', 0, 'host=127.0.0.1 port=80'),
                    ('decode-socks4a', '0401005000000001006578616d706c652e6f6e696f6e00', 0, 'host=example.onion port=80'),
                    ('decode-trailing', '050100050100030b6578616d706c652e636f6d0050cafe', 0, 'trailing-bytes=2'),
                    ('truncated', '05', 1, 'truncated SOCKS handshake'),
                    ('invalid-hex', 'xyz', 1, 'complete hexadecimal bytes')]:
                    check = command('socks-' + label, [*argv, '--parse', argument], timeout=120)
                    valid = check.returncode == expected_code and expected_output in check.stdout + check.stderr
                    report['tests'].append({'name': 'socks-' + label, 'passed': valid, 'exitCode': check.returncode,
                                            'stdout': 'logs/socks-' + label + '.stdout', 'stderr': 'logs/socks-' + label + '.stderr'})
                    if not valid:
                        entry['status'] = 'blocked'
                        report['blockers'].append({'stage': 'socks-' + label, 'message': check.stderr or 'unexpected parser output'})
                # Ship the actual upstream library and its compiled dependencies too.
                for library in sorted((build / 'lib').rglob('*')):
                    if library.is_file() and library.suffix in ('.rlib', '.wasm'):
                        destination = out / 'rust-libraries' / library.relative_to(build / 'lib')
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        if destination.exists():
                            destination.unlink()
                        try:
                            os.link(library, destination)
                        except OSError:
                            shutil.copyfile(library, destination)
                        report['artifacts'].append({'path': str(destination.relative_to(out)), 'sha256': digest(destination)})
            if not passed:
                report['blockers'].append({'stage': milestone + '-execution', 'message': test.stderr.strip() or 'expected output missing'})
        client_passed = report['milestones'].get('client', {}).get('status') == 'passed'
        report['tests'].append({'name': 'tor-bootstrap-and-connection', 'passed': client_passed,
                                'reason': 'Actual Tor bootstrap and outbound connection required.'})
        preflight = out / 'client-network-preflight/report.json'
        if preflight.is_file():
            diagnostic = json.loads(preflight.read_text())
            complete = 'artifact' in diagnostic and 'failure' not in diagnostic
            report['tests'].append({'name': 'client-network-dependency-compilation', 'passed': complete,
                                    'receipt': 'client-network-preflight/report.json'})
            if not complete:
                report['blockers'].append({'stage': 'client-network-dependency', 'message': diagnostic.get('failure', 'diagnostic build incomplete')})
            for source in [preflight, *sorted((preflight.parent / 'logs').glob('*'))]:
                if source.is_file():
                    report['artifacts'].append({'path': str(source.relative_to(out)), 'sha256': digest(source)})
        if report['milestones'].get('client', {}).get('status') == 'passed' and report['milestones'].get('socks', {}).get('status') == 'passed' and not any(not test['passed'] for test in report['tests']):
            report['status'] = 'passed'
        # Include pinned recipes and all dependency license notices with artifacts.
        for source in [HERE / 'source.json', HERE / 'README.md', HERE / 'socks/Cargo.lock', HERE / 'client/Cargo.lock']:
            destination = out / ('source.json' if source.name == 'source.json' else 'README.md' if source.name == 'README.md' else source.parent.name + '-Cargo.lock')
            if source.is_file():
                shutil.copyfile(source, destination)
                report['artifacts'].append({'path': destination.name, 'sha256': digest(destination)})
        for relative in ['build.py', 'source.json', 'README.md', 'socks/Cargo.toml', 'socks/Cargo.lock', 'socks/src/main.rs',
                         'client/Cargo.toml', 'client/Cargo.lock', 'client/src/main.rs', 'tests/test_runner.py', 'tests/test_recipe.py', 'tests/client_preflight.py',
                         *[str(p.relative_to(HERE)) for p in sorted((HERE / 'patches').iterdir()) if p.is_file()],
                         *[notice['path'] for notice in LOCK.get('licenses', [])]]:
            source = HERE / relative
            destination = out / 'recipe' / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
            report['artifacts'].append({'path': str(destination.relative_to(out)), 'sha256': digest(destination)})
        # Preserve all pinned source archives next to the standalone recipe so
        # its --offline mode works after extracting the compatibility bundle.
        for record in [*LOCK['crates'], LOCK['cliSource'], *([LOCK['repositoryArchive']] if 'repositoryArchive' in LOCK else [])]:
            source = fetch(record, args.offline)
            destination = out / 'recipe/cache/archives' / source.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                destination.unlink()
            try:
                os.link(source, destination)
            except OSError:
                shutil.copyfile(source, destination)
            report['artifacts'].append({'path': str(destination.relative_to(out)), 'sha256': digest(destination)})
        for milestone in ('socks', 'client'):
            build = out / (milestone + '-build')
            for source in [build / 'report.json', *sorted((build / 'logs').glob('*')), *sorted((build / 'macro-traces').glob('*'))]:
                if source.is_file():
                    report['artifacts'].append({'path': str(source.relative_to(out)), 'sha256': digest(source)})
        for source in sorted(logs.iterdir()):
            if source.is_file():
                report['artifacts'].append({'path': str(source.relative_to(out)), 'sha256': digest(source)})
        for file in sorted((out / 'licenses').rglob('*')) if (out / 'licenses').exists() else []:
            if file.is_file():
                report['artifacts'].append({'path': str(file.relative_to(out)), 'sha256': digest(file)})
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        report['blockers'].append({'stage': 'recipe', 'message': str(error)})
        print(error, file=sys.stderr)
    report['blockers'] = [b for b in report['blockers'] if b['stage'] != 'build-incomplete']
    if report['status'] == 'blocked' and not report['blockers']:
        report['blockers'].append({'stage': 'client-execution', 'message': 'Tor bootstrap and connection have not succeeded.'})
    write(out / 'report.json', report)
    if report['status'] == 'blocked':
        for blocker in report['blockers']:
            summary = {'stage': blocker['stage'], 'message': blocker['message'][:1600]}
            print('arti blocker: ' + json.dumps(summary), file=sys.stderr)
    print(f"arti: {report['status']}; report: {out / 'report.json'}")
    return 0 if report['status'] == 'passed' else 1

if __name__ == '__main__':
    sys.exit(main())
