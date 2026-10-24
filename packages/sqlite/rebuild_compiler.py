#!/usr/bin/env python3
"""Bootstrap the patched Clang consumer without rebuilding shared LLVM providers."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    root = Path(os.environ.get('WISP_BUILDTOOLS_ROOT', Path.home() / 'vise-buildtools')).resolve()
    sdk = Path(os.environ.get('WISP_WASI_SDK', root / 'clang/.toolchains/wasi-sdk-34.0-x86_64-linux')).resolve()
    headers = root / 'llvm/artifacts/llvm-24-d297af3-wasip3-o1/include'
    source = root / 'clang/src/clang_wasm_main.cpp'
    if '--wasi-sysroot' not in source.read_text():
        raise RuntimeError('apply patches/clang-wasi-target.patch in the buildtools checkout first')
    sys.path.insert(0, str(root))
    from llvm import shared as provider
    import wasm_tools
    sys.path.insert(0, str(root / 'llvm/scripts'))
    import shared as bootstrap
    metadata = provider.manifest()
    directory = provider.root()
    runtime = sdk / 'share/wasi-sysroot/lib/wasm32-wasip3'
    out = args.out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    log = []
    def run(argv):
        argv = [str(arg) for arg in argv]
        print(json.dumps(argv), flush=True)
        log.append(argv)
        subprocess.run(argv, check=True)
    with tempfile.TemporaryDirectory(prefix='.clang-consumer-', dir=out.parent) as temporary:
        work = Path(temporary)
        obj = work / 'driver.o'
        run([sdk / 'bin/clang++', '--target=wasm32-wasip3', '-std=c++17', '-O1', '-fPIC',
             '-fno-rtti', '-fno-exceptions', '-DNDEBUG', '-D_GNU_SOURCE', '-D__STDC_CONSTANT_MACROS',
             '-D__STDC_FORMAT_MACROS', '-D__STDC_LIMIT_MACROS', '-I', headers, '-c', source, '-o', obj])
        driver = work / 'driver.so'
        library = directory / 'lib/llvm24.so.wasm'
        run([sdk / 'bin/clang++', '--target=wasm32-wasip3', '-nostartfiles', '-shared',
             runtime / 'crt1-command.o', obj, '-Wl,-Bdynamic', library,
             '-Wl,--skip-wit-component,--no-entry,--export=__main_argc_argv', '-lrt', '-ldl', '-o', driver])
        for src, filename in {'libc.so':'libc.so', 'noeh/libc++.so':'libc++.so',
                              'noeh/libc++abi.so':'libc++abi.so', 'libdl.so':'libdl.so'}.items():
            run(wasm_tools.command('strip', '-d', '^name$', runtime / src, '-o', work / filename))
        linked = work / 'linked.wasm'
        run(wasm_tools.command('component', 'link', driver, library,
             *[f'{name}={work/name}' for name in ['libc++.so', 'libc++abi.so', 'libc.so', 'libdl.so']],
             '--stack-size', '16777216', '-o', linked))
        modules = work / 'modules'
        modules.mkdir()
        consumer = work / 'clang.component.wasm'
        run(wasm_tools.command('component', 'unbundle', linked, '--threshold', '524288',
                              '--module-dir', modules, '-o', consumer))
        known = {bootstrap.code_digest(directory / item['path']): item['name'] for item in metadata['coreModules']}
        names = {module.stem: known[bootstrap.code_digest(module)] for module in modules.glob('*.wasm')}
        if set(names.values()) != {item['name'] for item in metadata['coreModules']}:
            raise RuntimeError('rebuilt compiler does not use exactly the existing verified providers')
        bootstrap.rename_imports(consumer, names)
        run(wasm_tools.command('validate', consumer))
        shutil.copy2(consumer, out)
    if out == (root / 'clang/.toolchains/build-p3/bin/clang-wasm.component').resolve():
        metadata['consumers']['clang'] = {'sha256': digest(out), 'sizeBytes': out.stat().st_size}
        metadata['sourceInputs']['clang/src/clang_wasm_main.cpp'] = digest(source)
        (directory / 'manifest.json').write_text(json.dumps(metadata, indent=2) + '\n')
    receipt = {'compilerSha256': digest(out), 'compilerSourceSha256': digest(source),
               'sdkVersion': (sdk / 'VERSION').read_text(),
               'sharedLlvmModules': metadata['coreModules'], 'commands': log,
               'bootstrapOnly': True, 'applicationSourcesCompiledNatively': False}
    out.with_suffix(out.suffix + '.bootstrap.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(out)

if __name__ == '__main__':
    main()
