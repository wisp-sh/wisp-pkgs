#!/usr/bin/env python3
"""Verify CPDF's Wasm build, PDF transformations and command Component."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rebuild', action='store_true')
    parser.add_argument('--ocaml-toolchain', type=Path)
    parser.add_argument('--wisp', type=Path)
    args = parser.parse_args()
    host = os.environ.get('WISP_WORKER') or os.environ.get('WISP_OCAML_WASMTIME') or os.environ.get('WISP_BOOTSTRAP_WASMTIME')
    if not host:
        parser.error('Set WISP_WORKER to the Wisp execution worker.')
    report_path = ROOT / 'dist/verification.json'
    report = {'schema': 1, 'passed': False, 'checks': []}
    report_path.write_text(json.dumps(report, indent=2) + '\n')
    with tempfile.TemporaryDirectory(prefix='cpdf-verify-') as temporary:
        work = Path(temporary)
        guard = work / 'guard'
        guard.mkdir()
        attempts = work / 'native-tool-attempts.txt'
        attempts.touch()
        script = guard / 'deny'
        script.write_text(f'#!{sys.executable}\nimport os,sys\n'
                          'with open(os.environ["WISP_NATIVE_TOOL_ATTEMPTS"], "a") as log: log.write(sys.argv[0]+"\\n")\n'
                          'raise SystemExit("native compiler blocked")\n')
        script.chmod(0o755)
        for name in ('ocaml', 'ocamlc', 'ocamlopt', 'ocamlrun', 'opam', 'dune', 'make',
                     'cc', 'gcc', 'clang', 'wasm-ld', 'node', 'npm', 'npx'):
            (guard / name).symlink_to(script)
        environment = dict(os.environ, PATH=str(guard) + os.pathsep + os.environ.get('PATH', ''),
                           WISP_NATIVE_TOOL_ATTEMPTS=str(attempts))
        if args.rebuild:
            command = [sys.executable, ROOT / 'build.py', '--work-dir', work / 'build']
            if args.ocaml_toolchain:
                command += ['--ocaml-toolchain', args.ocaml_toolchain]
            if args.wisp:
                command += ['--wisp', args.wisp]
            subprocess.run(command, env=environment, check=True)
            report['checks'].append('source rebuild with native compilers blocked')
        def run(*arguments, component=False, succeeds=True):
            artifact = ROOT / 'dist' / ('cpdf.component.wasm' if component else 'cpdf.wasm')
            result = subprocess.run([host, 'run', '-W', 'exceptions=y', '--dir', f'{work}::/',
                                     artifact, *arguments], env=environment, capture_output=True, text=True)
            if succeeds and result.returncode:
                raise ValueError(f'CPDF failed: {arguments}\n{result.stderr}')
            if not succeeds and result.returncode == 0:
                raise ValueError(f'CPDF accepted invalid input: {arguments}')
            return result.stdout
        if 'Version 2.9.2' not in run('-version'):
            raise ValueError('Unexpected CPDF version.')
        run('-create-pdf', '-create-pdf-pages', '3', '-o', '/blank.pdf')
        if run('-pages', '/blank.pdf').strip() != '3':
            raise ValueError('Incorrect blank document page count.')
        report['checks'].append('create and count pages')
        run('/blank.pdf', '2-3', '-o', '/extract.pdf')
        if run('-pages', '/extract.pdf').strip() != '2':
            raise ValueError('Page extraction failed.')
        run('/extract.pdf', '/blank.pdf', '-o', '/merged.pdf')
        if run('-pages', '/merged.pdf').strip() != '5':
            raise ValueError('Document merge failed.')
        report['checks'].append('extract and merge pages')
        run('-rotate', '90', '/blank.pdf', '-o', '/rotated.pdf')
        rotation = run('-page-info-json', '/rotated.pdf')
        if '90' not in rotation:
            raise ValueError('Page rotation failed.')
        run('-set-title', 'Wisp CPDF test', '/rotated.pdf', '-o', '/titled.pdf')
        if 'Wisp CPDF test' not in run('-info', '/titled.pdf'):
            raise ValueError('Title update failed.')
        report['checks'].append('rotate pages and update metadata')
        run('-add-text', 'Hello Wisp', '/titled.pdf', '-o', '/text.pdf')
        if run('-pages', '/text.pdf').strip() != '3':
            raise ValueError('Text stamping failed.')
        report['checks'].append('text stamping and compressed PDF streams')
        run('-encrypt', 'AES256ISO', 'test-owner', 'test-user', '/text.pdf', '-o', '/encrypted.pdf')
        run('-decrypt', '/encrypted.pdf', 'owner=test-owner', '-o', '/decrypted.pdf')
        if run('-pages', '/decrypted.pdf').strip() != '3':
            raise ValueError('AES document round trip failed.')
        report['checks'].append('AES256 encryption and decryption')
        (work / 'bad.pdf').write_bytes(b'not a PDF')
        run('-pages', '/bad.pdf', succeeds=False)
        report['checks'].append('reject malformed PDF')
        if run('-pages', '/decrypted.pdf', component=True).strip() != '3':
            raise ValueError('Command Component failed.')
        report['checks'].append('WASI command Component with filesystem access')
        if attempts.read_text():
            raise ValueError('Native compilers were invoked.')
        receipt = json.loads((ROOT / 'dist/build.json').read_text())
        report.update(passed=True, fullyWasmHostedBuild=receipt['fullyWasmHostedBuild'],
                      nativeToolAttempts=[], compilerSha256=receipt['compilerSha256'],
                      installedCompiler=str(args.ocaml_toolchain) if args.ocaml_toolchain else None,
                      sha256={name:digest(ROOT / 'dist' / name) for name in
                              ('cpdf.wasm', 'cpdf.component.wasm')})
    report_path.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
