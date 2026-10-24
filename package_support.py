"""Shared file, process and tool discovery helpers for package recipes."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent


def digest(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')
    temporary.replace(path)


def checkout_root(name: str, legacy: str) -> Path:
    """Prefer Wisp-named sibling checkouts, retaining existing local layouts."""
    current = ROOT.parent / name
    if current.is_dir():
        return current
    previous = ROOT.parent / legacy
    return previous if previous.is_dir() else current


def environment() -> dict[str, str]:
    env = dict(os.environ)
    buildtools = Path(env.get('WISP_BUILDTOOLS_ROOT', checkout_root('wisp-buildtools', 'vise-buildtools'))).resolve()
    vise = Path(env.get('WISP_ROOT', checkout_root('wisp', 'vise'))).resolve()
    hosts = vise / '.tools/shared-hosts'
    defaults = {
        'WISP_BUILDTOOLS_ROOT': buildtools,
        'WISP_ROOT': vise,
        'WISP_WASMTIME': hosts / 'vise-wasmtime-49.0.1/wasmtime',
        'WISP_BOOTSTRAP_WASMTIME': hosts / 'wasmtime-49.0.1/wasmtime',
        'WISP_WASMTIME_PYTHON': hosts / 'wasmtime-python-49.0.0',
        'WISP_RUST_WASMTIME': hosts / 'vise-wasmtime-49.0.1/wasmtime',
        'WISP_RUST': buildtools / 'rust/dist/compiler',
        'WISP_GO_TOOLCHAIN': buildtools / 'go/dist/go-toolchain-full-1.27.2',
        'WISP_CLANG': buildtools / 'clang/.toolchains/build-p3/bin/clang-wasm.component',
        'WISP_CLANG_RESOURCE_DIR': buildtools / 'clang/include',
        'WISP_LLVM': buildtools / 'llvm/dist/shared',
        'WISP_PREVIEW1_ADAPTER': vise / '.tools/build/wasi_snapshot_preview1.reactor.wasm',
        'WISP_NODE': vise / '.tools/build/node-v24.20.0-linux-x64/bin/node',
        'WISP_JCO': vise / '.tools/library-js/node_modules/.bin/jco',
        'WISP_CLI': vise / 'target/debug/wisp',
    }
    for key, value in defaults.items():
        env.setdefault(key, str(value))
    temporary = ROOT / '.cache/tmp'
    temporary.mkdir(parents=True, exist_ok=True)
    env.setdefault('TMPDIR', str(temporary))
    env.setdefault('RAYON_NUM_THREADS', '2')
    env.setdefault('TOKIO_WORKER_THREADS', '2')
    cli = Path(env['WISP_CLI'])
    if cli.is_file():
        env['WISP_CLI'] = str(freeze_tool(cli))
    return env


def freeze_tool(path: Path) -> Path:
    """Keep one executable version through generation and admission."""
    payload = path.read_bytes()
    checksum = hashlib.sha256(payload).hexdigest()
    directory = ROOT / '.cache/tooling'
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (path.name.split('-')[0] + '-' + checksum)
    if not target.exists():
        temporary = directory / (target.name + f'.{os.getpid()}.pending')
        try:
            temporary.write_bytes(payload)
            temporary.chmod(0o755)
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
    if digest(target) != checksum:
        raise ValueError('frozen executable checksum mismatch: ' + str(target))
    return target


def run(command, *, out: Path, label: str, report: dict, env=None,
        cwd: Path | None = None, timeout=600, check=True):
    command = [str(part) for part in command]
    start = time.monotonic()
    result = subprocess.run(command, cwd=cwd, env=env, text=True,
                            capture_output=True, timeout=timeout)
    logs = out / 'logs'
    logs.mkdir(exist_ok=True)
    log = logs / f'{label}.log'
    log.write_text(result.stdout + result.stderr)
    report.setdefault('commands', []).append({
        'argv': command, 'cwd': str(cwd) if cwd else None,
        'exitCode': result.returncode, 'seconds': round(time.monotonic() - start, 3),
        'log': str(log.relative_to(out)),
    })
    write_json(out / 'report.json', report)
    if check and result.returncode:
        raise RuntimeError(f'{label} failed ({result.returncode}): {log}\n{result.stderr[-4000:]}')
    return result


def native_guards(out: Path, env: dict[str, str]) -> tuple[dict[str, str], Path]:
    guard = out / 'native-guards'
    guard.mkdir(exist_ok=True)
    log = guard / 'attempts.log'
    for name in ('node', 'nodejs', 'npm', 'npx', 'esbuild', 'rustc', 'cargo',
                 'go', 'clang', 'clang++', 'gcc', 'g++', 'cc', 'c++', 'wasm-tools',
                 'zig', 'nim', 'swift', 'swiftc', 'java', 'javac', 'kotlin',
                 'kotlinc', 'grain', 'asc', 'wasm-opt', 'wasm-ld', 'ld.lld'):
        script = guard / name
        # Python repr handles paths without asking the shell to interpolate them.
        script.write_text(f'#!{sys.executable}\nfrom pathlib import Path\n'
                          f'with Path({str(log)!r}).open("a") as f: f.write({name!r} + "\\n")\n'
                          'raise SystemExit(97)\n')
        script.chmod(0o755)
    return {**env, 'PATH': str(guard) + os.pathsep + env.get('PATH', '')}, log


def artifact(out: Path, path: Path) -> dict:
    relative = path.resolve().relative_to(out.resolve()).as_posix()
    return {'path': relative, 'sha256': digest(path), 'bytes': path.stat().st_size}
