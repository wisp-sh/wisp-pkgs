#!/usr/bin/env python3
"""Build pinned upstream YAML TypeScript with Wasmtime-hosted compilers."""
from __future__ import annotations
import argparse, fcntl, hashlib, io, json, os, shutil, sys, tarfile, urllib.request
from pathlib import Path
PACKAGE=Path(__file__).resolve().parent
ROOT=PACKAGE.parents[1]
sys.path.insert(0,str(ROOT))
from package_support import artifact,digest,environment,native_guards,run as _run,write_json

from contextlib import contextmanager
_LOCK_DEPTH = 0
@contextmanager
def memory_lock():
    global _LOCK_DEPTH
    if _LOCK_DEPTH:
        _LOCK_DEPTH += 1
        try: yield
        finally: _LOCK_DEPTH -= 1
        return
    lock=ROOT/'.cache/compiler-memory.lock';lock.parent.mkdir(parents=True,exist_ok=True)
    with lock.open('a') as stream:
        fcntl.flock(stream,fcntl.LOCK_EX)
        _LOCK_DEPTH=1
        try: yield
        finally: _LOCK_DEPTH=0

def run(command, **kwargs):
    with memory_lock():
        memory={line.split(':',1)[0]:line.split(':',1)[1].strip() for line in Path('/proc/meminfo').read_text().splitlines()}
        resources={'label':kwargs.get('label'),'diskAvailableBytes':shutil.disk_usage(ROOT).free,'memoryAvailableKiB':int(memory['MemAvailable'].split()[0]),'swapFreeKiB':int(memory['SwapFree'].split()[0]),'compilerLock':str(ROOT/'.cache/compiler-memory.lock')}
        kwargs['report'].setdefault('resourceChecks',[]).append(resources)
        if resources['diskAvailableBytes']<32*1024*1024:raise ValueError('less than 32 MiB free before '+str(kwargs.get('label')))
        if resources['memoryAvailableKiB']<256*1024:raise ValueError('less than 256 MiB available before '+str(kwargs.get('label')))
        return _run(command,**kwargs)

def sources(offline):
    spec=json.loads((PACKAGE/'source.json').read_text())
    work=ROOT/'.cache/round2'/spec['name']; work.mkdir(parents=True,exist_ok=True)
    archive=work/'source.tar.gz'
    if not archive.exists():
        if offline: raise ValueError('offline source archive missing')
        archive.write_bytes(urllib.request.urlopen(spec['url'],timeout=60).read())
    if digest(archive)!=spec['sha256']: raise ValueError('source checksum mismatch')
    src=work/'work';src.mkdir(exist_ok=True)
    upstream=src/'upstream';upstream.mkdir(exist_ok=True)
    with tarfile.open(archive) as tar:
        for member in tar:
            parts=Path(member.name).parts
            if not parts or '..' in parts or member.name.startswith('/'): raise ValueError('unsafe archive path')
            target=upstream.joinpath(*parts[1:])
            if member.isdir(): target.mkdir(parents=True,exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(tar.extractfile(member).read())
            else: raise ValueError('unsupported source archive entry')
    return spec,src,upstream

def notices(out,upstream):
    target=out/'notices';target.mkdir(exist_ok=True)
    spec=json.loads((PACKAGE/'source.json').read_text())
    for name,expected in spec.get('noticeFiles',{}).items():
        if digest(PACKAGE/'notices'/name)!=expected:raise ValueError('notice checksum mismatch: '+name)
    for p in upstream.glob('LICENSE*'): shutil.copyfile(p,target/p.name)
    for p in (PACKAGE/'notices').glob('*'):
        if p.is_file(): shutil.copyfile(p,target/p.name)
    groups={}
    for p in sorted(target.iterdir()):
        if p.name.endswith('.cdx.json'): continue
        data=p.read_bytes();group=groups.setdefault(hashlib.sha256(data).hexdigest(),[[],data]);group[0].append(p.name)
    combined=b''.join(('Files: '+', '.join(names)+'\n\n').encode()+data+b'\n\n' for names,data in groups.values())
    (out/'THIRD-PARTY-NOTICES.txt').write_bytes(combined)
    return combined

def retain_inputs(out):
    spec=json.loads((PACKAGE/'source.json').read_text());target=out/'sources';target.mkdir(exist_ok=True)
    archive=ROOT/'.cache/round2'/spec['name']/'source.tar.gz'
    if digest(archive)!=spec['sha256']:raise ValueError('source archive checksum changed')
    shutil.copyfile(archive,target/'source.tar.gz')
    if (PACKAGE/'compiler-patches').exists():shutil.copytree(PACKAGE/'compiler-patches',out/'compiler-evidence',dirs_exist_ok=True)
    for filename in ['browser-process.ts','browser-buffer.ts','check-library.mjs']:
        if (PACKAGE/filename).is_file():shutil.copyfile(PACKAGE/filename,out/filename)

def package_library(out,report,env):
    with memory_lock():
        retain_inputs(out)
        spec=json.loads((PACKAGE/'source.json').read_text());name=spec['name'];version=spec['version']
        if name=='python-markdown':version='3.9.0';report['packageVersion']=version
        component=out/'component.wasm'
        license_id={'yaml':'ISC','as-bignum':'Apache-2.0','python-markdown':'BSD-3-Clause'}[name]
        (out/'wisp.toml').write_text(f'[package]\nname = "wisp:{name}"\nversion = "{version}"\n\n[component]\npath = "component.wasm"\nsha256 = "{digest(component)}"\n\n[metadata]\ndescription = "Upstream {name} Wasm library"\nlicense = "{license_id}"\nnotice-files = ["THIRD-PARTY-NOTICES.txt"]\n')
        (out/'wit').mkdir(exist_ok=True);shutil.copyfile(PACKAGE/'world.wit',out/'wit/world.wit')
        if (PACKAGE/'wit-deps').exists():shutil.copytree(PACKAGE/'wit-deps',out/'wit/deps',dirs_exist_ok=True)
        if (out/'library').exists(): raise ValueError('library output already exists; use a fresh --out')
        for command,label in [([env['WISP_CLI'],'library','pack',out,'--out',out/'library'],'library-pack'),([env['WISP_CLI'],'library','validate',out/'library'],'library-validate')]:
            run(command,out=out,label=label,report=report,env=env,timeout=900)
        if (PACKAGE/'check-library.mjs').exists():
            shutil.copyfile(PACKAGE/'check-library.mjs',out/'check-library.mjs')
            run([env['WISP_NODE'],out/'check-library.mjs'],out=out,label='node-consumer',report=report,env=env,timeout=180)
            report['tests'].append({'name':'generated npm consumer: public API, errors and 100 repeated calls','passed':True})
        combined=(out/'THIRD-PARTY-NOTICES.txt').read_bytes()
        for filename in ['node.tgz','rust.crate']:
            with tarfile.open(out/'library'/filename) as tar:
                matches=[m for m in tar if m.isfile() and '/notices/' in m.name and m.name.endswith('/THIRD-PARTY-NOTICES.txt')]
                if len(matches)!=1 or tar.extractfile(matches[0]).read()!=combined: raise ValueError('archive notices missing: '+filename)
        report['tests'].append({'name':'validated npm/Rust archives retain notices','passed':True})

