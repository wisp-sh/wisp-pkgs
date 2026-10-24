#!/usr/bin/env python3
"""Build CPDF and CamlPDF from pinned sources with the Wasm OCaml toolchain."""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
LOCK = json.loads((ROOT / 'source.lock.json').read_text())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--buildtools', type=Path, default=ROOT.parent.parent / 'wisp-buildtools')
    parser.add_argument('--ocaml-toolchain', type=Path, help='installed OCaml package directory')
    parser.add_argument('--wisp', type=Path, help='also produce Wisp component build output')
    parser.add_argument('--work-dir', type=Path, default=ROOT / 'build')
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    tools = args.buildtools.resolve()
    ocaml = (args.ocaml_toolchain or tools / 'ocaml').resolve()
    sys.path.insert(0, str(ocaml))
    from runner import digest, manifest, ocamlc
    import backend
    compiler = manifest()
    work = args.work_dir.resolve()
    work.mkdir(parents=True, exist_ok=True)
    source_files = {}
    for name, selected in LOCK['sources'].items():
        source = ROOT / 'upstream' / name
        revision = (subprocess.check_output(['git', '-C', source, 'rev-parse', 'HEAD'], text=True).strip()
                    if (source / '.git').exists() else (source / '.source-revision').read_text().strip())
        if revision != selected['revision']:
            raise ValueError(f'{name} must be checked out at {selected["revision"]}')
        destination = work / name
        destination.mkdir(exist_ok=True)
        for path in sorted(source.iterdir()):
            if path.suffix in ('.ml', '.mli', '.c', '.h') or path.name in ('LICENSE', 'LICENSE.md', 'Makefile'):
                target = destination / path.name
                checksum = digest(path)
                if not target.exists() or digest(target) != checksum:
                    shutil.copy2(path, target)
                source_files[f'{name}/{path.name}'] = checksum
    for path in (ROOT / 'ports').iterdir():
        if path.is_file():
            shutil.copy2(path, work / path.name)
            source_files[f'ports/{path.name}'] = digest(path)
    inputs = {'sources': source_files, 'compiler': compiler['sha256']}
    state = work / 'compiled.json'
    resume = args.resume and state.exists() and json.loads(state.read_text()) == inputs
    includes = ['-I', '/work', '-I', '/work/camlpdf', '-I', '/work/cpdf-source']
    groups = {}
    for name in LOCK['sources']:
        makefile = (work / name / 'Makefile').read_text().replace('\\\n', ' ')
        variables = ['PDFMODS'] if name == 'camlpdf' else ['NONDOC', 'DOC']
        modules = [module for variable in variables for module in
                   re.search(rf'(?m)^{variable} = (.*)$', makefile).group(1).split()]
        sources = [f'/work/{name}/{module}{suffix}' for module in modules for suffix in ('.ml', '.mli')]
        result = ocamlc(work, *includes, '-depend', '-sort', *sources, capture=True)
        groups[name] = shlex.split(result.stdout)
    if not resume:
        ocamlc(work, '-w', '-a', '-c', '/work/unix.ml')
        for name in ('camlpdf', 'cpdf-source'):
            print(f'Compiling {name} inside Wasm', flush=True)
            ocamlc(work, *includes, '-w', '-a', '-c', *groups[name])
            modules = [str(Path(p).with_suffix('.cmo')) for p in groups[name] if p.endswith('.ml')]
            archive = 'camlpdf' if name == 'camlpdf' else 'cpdf'
            ocamlc(work, *includes, '-a', '-o', f'/work/{archive}.cma', *modules)
        ocamlc(work, *includes, '-w', '-a', '-c', '/work/cpdf-source/cpdfcommandrun.ml')
        state.write_text(json.dumps(inputs, indent=2) + '\n')
    ocamlc(work, *includes, '-output-obj', '-o', '/work/cpdf.c',
           '/work/unix.cmo', '/work/camlpdf.cma', '/work/cpdf.cma',
           '/work/cpdf-source/cpdfcommandrun.cmo')
    c_sources = ['/work/cpdf.c', '/work/unix.c', '/ocaml/src/command.c',
                 *[f'/work/camlpdf/{name}' for name in
                   ('flatestubs.c', 'rijndael-alg-fst.c', 'stubs-aes.c', 'sha2.c', 'stubs-sha2.c')],
                 '/work/cpdf-source/gpc.c', '/work/cpdf-source/gpcml.c']
    print('Compiling C stubs and linking CPDF inside Wasm LLVM', flush=True)
    backend.build(work, c_sources, '/work/cpdf.wasm', includes=['/work/camlpdf', '/work/cpdf-source'])
    dist = ROOT / 'dist'
    dist.mkdir(exist_ok=True)
    shutil.copy2(work / 'cpdf.wasm', dist / 'cpdf.wasm')
    library = dist / 'ocaml'
    library.mkdir(exist_ok=True)
    for name in ('camlpdf', 'cpdf-source'):
        for path in (work / name).iterdir():
            if path.suffix in ('.cmi', '.mli'):
                shutil.copy2(path, library / path.name)
    for name in ('cpdf.cma', 'camlpdf.cma'):
        shutil.copy2(work / name, library / name)
    for name in ('unix.cmi', 'unix.cmo'):
        shutil.copy2(work / name, library / name)
    stubs = library / 'stubs'
    stubs.mkdir(exist_ok=True)
    for index, source in enumerate(c_sources):
        if source not in ('/work/cpdf.c', '/ocaml/src/command.c'):
            shutil.copy2(work / f'backend-{index}.o', stubs / (Path(source).stem + '.o'))
    receipt = {'schema': 1, 'package': 'coherentpdf:cpdf', 'version': LOCK['version'],
               'sourceLock': LOCK, 'fullyWasmHostedBuild': True,
               'compilerVersion': compiler['version'], 'compilerSha256': digest(ocaml / 'dist/manifest.json'),
               'outputSha256': digest(dist / 'cpdf.wasm'), 'inputs': inputs,
               'limits': ['WASI Preview 1 filesystem capabilities', 'No external subprocess tools',
                          'Unix port exposes time and localtime; timezone is UTC']}
    (dist / 'build.json').write_text(json.dumps(receipt, indent=2) + '\n')
    adapter = ROOT / '.downloads/wasi_snapshot_preview1.command.wasm'
    if digest(adapter) != LOCK['commandAdapter']['sha256']:
        raise ValueError('Command adapter checksum mismatch; run fetch.py.')
    sys.path.insert(0, str(tools))
    import wasm_tools
    subprocess.run(wasm_tools.command('component', 'new', dist / 'cpdf.wasm', '--adapt',
                   f'wasi_snapshot_preview1={adapter}', '-o', dist / 'cpdf.component.wasm'), check=True)
    subprocess.run(wasm_tools.command('validate', dist / 'cpdf.component.wasm'), check=True)
    with tempfile.TemporaryDirectory(prefix='.wisp-', dir=work) as temporary:
        project = Path(temporary) / 'project'
        subprocess.run([sys.executable, tools / 'toolchains.py', 'wisp-project',
                        dist / 'cpdf.component.wasm', '--name', 'coherentpdf:cpdf', '--version',
                        LOCK['version'], '-o', project], check=True)
        shutil.copy2(project / 'wisp.toml', dist / 'wisp.toml')
        shutil.copytree(project / 'wit', dist / 'wit', dirs_exist_ok=True)
        if args.wisp:
            release = Path(temporary) / 'release'
            subprocess.run([args.wisp.resolve(), 'build', project, '--component-only', '--out', release], check=True)
            if (dist / 'release').exists():
                shutil.rmtree(dist / 'release')
            shutil.copytree(release, dist / 'release')
    print(f'Built {dist / "cpdf.wasm"}', flush=True)


if __name__ == '__main__':
    main()
