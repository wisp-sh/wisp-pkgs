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

def wave_string(text):
    """Decode Wasmtime WAVE strings, including its non-JSON apostrophe escape."""
    text=text.strip()
    if not (text.startswith('"') and text.endswith('"')):raise ValueError('expected WAVE string')
    result=[];index=1;escapes={'n':'\n','r':'\r','t':'\t','0':'\0','\\':'\\','"':'"',"'":"'"}
    while index<len(text)-1:
        char=text[index];index+=1
        if char!='\\':result.append(char);continue
        char=text[index];index+=1
        if char in escapes:result.append(escapes[char]);continue
        if char=='u' and text[index]=='{':
            end=text.index('}',index);result.append(chr(int(text[index+1:end],16)));index=end+1;continue
        if char=='u':result.append(chr(int(text[index:index+4],16)));index+=4;continue
        raise ValueError('unsupported WAVE escape '+char)
    return ''.join(result)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,default=ROOT/'out/round2/yaml');p.add_argument('--offline',action='store_true');p.add_argument('--reuse-component',action='store_true');args=p.parse_args()
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    report={'schemaVersion':1,'name':'yaml','version':'2.8.1','status':'blocked','artifacts':[],'tests':[],'blockers':[],'commands':[],'fullyWasmHostedBuild':True}
    
    if args.reuse_component and (out/'report.json').exists():
        previous=json.loads((out/'report.json').read_text());report['commands']=previous.get('commands',[]);report['resourceChecks']=previous.get('resourceChecks',[])
    write_json(out/'report.json',report)
    try:
        spec,src,upstream=sources(args.offline);report['source']=spec
        # Apply upstream's own browser substitutions before the WASI TS compiler.
        for filename in ['browser-process.ts','browser-buffer.ts']:
            shutil.copyfile(PACKAGE/filename,upstream/'src'/filename)
        changes={'src/parse/parser.ts':('../browser-process','node:process'),'src/compose/composer.ts':('../browser-process','node:process'),'src/log.ts':('./browser-process','node:process'),'src/schema/yaml-1.1/binary.ts':('../../browser-buffer','node:buffer')}
        import difflib
        patches=[]
        for filename,(replacement,original) in changes.items():
            path=upstream/filename;before=path.read_text();after=before.replace("'"+original+"'", "'"+replacement+"'");path.write_text(after)
            patches.extend(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='a/'+filename,tofile='b/'+filename))
        (out/'browser-target.patch').write_text(''.join(patches))
        for name in ['entry.ts','world.wit']:shutil.copyfile(PACKAGE/name,src/name)
        env,attempts=native_guards(out,environment());attempts.touch(exist_ok=True);component=out/'component.wasm'
        if not args.reuse_component:
            run([sys.executable,Path(env['WISP_BUILDTOOLS_ROOT'])/'javascript/compile.py',src/'entry.ts','--module-root',src,'--wit',src/'world.wit','--world','yaml','--stub-wasi','--timeout','300','-o',component],out=out,label='compile',report=report,env=env,timeout=900)
        receipt=json.loads((out/'component.wasm.build.json').read_text())
        if receipt['output']['sha256']!=digest(component) or not receipt['fullyWasmHostedBuild']:raise ValueError('invalid compiler receipt')
        for item in receipt['bundleInputs']:
            if digest(Path(item['path']))!=item['sha256']:raise ValueError('changed compiler input')
        if not any('/upstream/src/' in x['path'] and x['path'].endswith('.ts') for x in receipt['bundleInputs']):raise ValueError('upstream TypeScript not compiled')
        with memory_lock():
            cases=[('mapping','parse-yaml','name: 世界\nitems: [1, true, null]\n',{'ok':True,'value':{'name':'世界','items':[1,True,None]}}),('aliases','parse-yaml','base: &x {a: 1}\ncopy: *x',{'ok':True,'value':{'base':{'a':1},'copy':{'a':1}}}),('multi-document','parse-documents','---\na: 1\n---\n- 二\n',{'ok':True,'value':[{'a':1},['二']]}),('stringify','stringify-json','{"name":"世界"}',{'ok':True,'value':'name: 世界\n'}),('syntax-error','parse-yaml','a: [',None),('json-error','stringify-json','invalid',None),('duplicate-key','parse-yaml','a: 1\na: 2',None)]
            for name,fn,text,expected in cases:
                r=run([env['WISP_WASMTIME'],'run','-C','cache=y','-O','opt-level=0','--invoke',fn+'('+json.dumps(text,ensure_ascii=False)+')',component],out=out,label='test-'+name,report=report,env=env,timeout=180)
                actual=json.loads(wave_string(r.stdout))
                if expected is None:
                    if actual.get('ok') is not False or not actual.get('error'):raise ValueError(name+' expected error')
                elif actual!=expected:raise ValueError(f'{name}: {actual!r} != {expected!r}')
                report['tests'].append({'name':name,'passed':True,'actual':actual})
        if attempts.exists() and attempts.read_text():raise ValueError('native application compiler invoked')
        report['tests'].append({'name':'native compiler guard','passed':True})
        notices(out,upstream)
        for name in ['source.json','entry.ts','world.wit','README.md']:shutil.copyfile(PACKAGE/name,out/name)
        package_library(out,report,environment())
        report['status']='passed'
    except (Exception,KeyboardInterrupt) as error:
        report['blockers'].append({'stage':'build-or-test','message':str(error) or type(error).__name__});print(error,file=sys.stderr)
    report['artifacts']=[artifact(out,p) for p in sorted(out.rglob('*')) if p.is_file() and ('native-guards' not in p.parts or p.name=='attempts.log') and p.name!='report.json' and '.pending' not in p.name]
    write_json(out/'report.json',report);print(report['status'],report['name']);return 0 if report['status']=='passed' else 1
if __name__=='__main__':raise SystemExit(main())
