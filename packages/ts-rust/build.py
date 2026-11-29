#!/usr/bin/env python3
"""Package the pinned ts-rust Wasm compiler using Wasmtime-hosted Rust."""
from __future__ import annotations
import argparse
import concurrent.futures
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import urllib.request

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from package_support import artifact,digest,environment,native_guards,run,write_json


def fetch(record,cache,offline):
    target=cache/record.get('archive',f"{record['name']}-{record['version']}.crate")
    if target.is_file():
        if digest(target)!=record['sha256']:raise RuntimeError('archive checksum mismatch: '+str(target))
        return target
    for bundled in [ROOT/'source'/target.name,ROOT.parent/'source'/target.name]:
        if bundled.is_file() and digest(bundled)==record['sha256']:
            shutil.copyfile(bundled,target);return target
    cargo_home = Path(os.environ.get('CARGO_HOME', Path.home() / '.cargo'))
    cached=next((p for p in (cargo_home / 'registry/cache').glob('*/'+target.name) if digest(p)==record['sha256']),None)
    if cached:shutil.copyfile(cached,target);return target
    if offline:raise RuntimeError('offline archive absent: '+str(target))
    pending=target.with_suffix('.download')
    try:
        request=urllib.request.Request(record.get('url'),headers={'User-Agent':'wisp-pkgs/ts-rust'})
        with urllib.request.urlopen(request,timeout=120) as src,pending.open('wb') as dst:shutil.copyfileobj(src,dst)
        if digest(pending)!=record['sha256']:raise RuntimeError('download checksum mismatch: '+record['url'])
        pending.replace(target)
    finally:pending.unlink(missing_ok=True)
    return target


def upstream(archive,cache,spec):
    prefix='ts-rust-'+spec['commit']
    source=cache/'source'/prefix
    with tarfile.open(archive) as tar:
        members=tar.getmembers()
        if any(not (m.name==prefix or m.name.startswith(prefix+'/')) or '..' in Path(m.name).parts or not(m.isfile() or m.isdir()) for m in members):
            raise RuntimeError('unsafe upstream archive')
        if not source.exists():tar.extractall(cache/'source',filter='data')
        files={m.name[len(prefix)+1:]:hashlib.sha256(tar.extractfile(m).read()).hexdigest() for m in members if m.isfile()}
    actual={p.relative_to(source).as_posix():digest(p) for p in source.rglob('*') if p.is_file()}
    if files!=actual:raise RuntimeError('upstream source differs from pinned archive')
    if digest(source/'Cargo.lock')!=spec['cargoLockSha256']:raise RuntimeError('Cargo.lock mismatch')
    return source,files


def vendor(spec,cache,offline):
    archives=cache/'archives';archives.mkdir(exist_ok=True)
    directory=cache/'vendor';directory.mkdir(exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as workers:
        inputs=list(workers.map(lambda r:fetch(r,archives,offline),spec['crates']))
    patches=json.loads((HERE/'dependency-patches.json').read_text())
    for record,archive in zip(spec['crates'],inputs):
        name=record['name']+'-'+record['version'];dest=directory/name
        changes=[r for r in patches if r['crate']==record['name'] and r['version']==record['version']]
        with tarfile.open(archive) as tar:
            members=tar.getmembers()
            if any(not m.name.startswith(name+'/') or '..' in Path(m.name).parts or not(m.isfile() or m.isdir()) for m in members):raise RuntimeError('unsafe crate archive')
            checks={m.name[len(name)+1:]:hashlib.sha256(tar.extractfile(m).read()).hexdigest() for m in members if m.isfile()}
            if not dest.exists():tar.extractall(directory,filter='data')
        for change in changes:
            patch=HERE/change['adapter']
            if checks.get(change['file'])!=change['originalSha256'] or digest(patch)!=change['patchedSha256']:raise RuntimeError('dependency adapter pin mismatch')
            current=dest/change['file']
            if digest(current)==change['originalSha256']:shutil.copyfile(patch,current)
            checks[change['file']]=change['patchedSha256']
        actual={p.relative_to(dest).as_posix():digest(p) for p in dest.rglob('*') if p.is_file() and p.name!='.cargo-checksum.json'}
        if actual!=checks:raise RuntimeError('vendored source inventory mismatch: '+name)
        checksum=dest/'.cargo-checksum.json'
        expected=dict(files=checks,package=record['sha256'])
        if checksum.exists():
            if json.loads(checksum.read_text())!=expected:raise RuntimeError('vendor checksum metadata mismatch: '+name)
        else:write_json(checksum,expected)
    return directory,inputs


def copy_notices(source,vendored,compiler,out):
    dest=out/'notices';dest.mkdir(exist_ok=True)
    files=[source/'LICENSE',source/'NOTICE.md',source/'UPSTREAM.md',source/'UPSTREAM.json',*sorted((source/'licenses').rglob('*'))]
    records=[]
    def put(path,name):
        target=dest/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target)
        records.append(dict(path=name,sha256=digest(target),bytes=target.stat().st_size))
    for path in files:
        if path.is_file():put(path,'upstream/'+path.relative_to(source).as_posix())
    for path in sorted(vendored.iterdir()):
        for notice in sorted(path.rglob('*')):
            if notice.is_file() and (notice.name.upper().startswith(('LICENSE','LICENCE','COPYING','NOTICE','UNLICENSE','COPYRIGHT'))
                    or any(part.upper() in {'LICENSE','LICENSES','LICENCE','LICENCES','COPYING','NOTICE','NOTICES','UNLICENSE','COPYRIGHT'}
                           for part in notice.relative_to(path).parts[:-1])):
                put(notice,'dependencies/'+path.name+'/'+notice.relative_to(path).as_posix())
    for path in sorted((compiler/'licenses').rglob('*')):
        if path.is_file():put(path,'rust-runtime/'+path.relative_to(compiler/'licenses').as_posix())
    write_json(out/'notice-inputs.json',records)
    return records


def npm_archive(directory,target):
    with target.open('wb') as stream, gzip.GzipFile(filename='',fileobj=stream,mode='wb',mtime=0) as compressed, tarfile.open(fileobj=compressed,mode='w',format=tarfile.PAX_FORMAT) as tar:
        for path in sorted(directory.rglob('*')):
            if not path.is_file():continue
            info=tar.gettarinfo(str(path),'package/'+path.relative_to(directory).as_posix())
            info.uid=info.gid=0;info.uname=info.gname='';info.mtime=0
            with path.open('rb') as stream:tar.addfile(info,stream)


def library_archive(directory,target):
    """Retain target libraries without duplicating large uncompressed caches."""
    records=[]
    with target.open('wb') as stream, gzip.GzipFile(filename='',fileobj=stream,mode='wb',mtime=0) as compressed, tarfile.open(fileobj=compressed,mode='w',format=tarfile.PAX_FORMAT) as tar:
        for path in sorted(directory.rglob('*')):
            if not path.is_file():continue
            name=path.relative_to(directory).as_posix()
            info=tar.gettarinfo(str(path),'rust-libraries/'+name)
            info.uid=info.gid=0;info.uname=info.gname='';info.mtime=0
            with path.open('rb') as stream:tar.addfile(info,stream)
            records.append(dict(path=name,sha256=digest(path),bytes=path.stat().st_size))
    with tarfile.open(target) as tar:
        for record in records:
            payload=tar.extractfile('rust-libraries/'+record['path']).read()
            if len(payload)!=record['bytes'] or hashlib.sha256(payload).hexdigest()!=record['sha256']:
                raise RuntimeError('Rust library archive mismatch: '+record['path'])
    return records


def verify_total_cmp(compiler,out,cargo,env,execute,test):
    build=ROOT/'build/ts-rust/totalcmp-proof'
    argv=[sys.executable,'-I',compiler/'scripts/runner.py','build','--manifest-path',HERE/'probes/total-cmp/Cargo.toml',
          '--out-dir',build,'--report',build/'report.json','--cargo',cargo,'--offline']
    if (build/'report.json').is_file():argv.append('--resume')
    execute('compile-feature-probe',argv)
    result=execute('execute-feature-probe',[env.get('WISP_CWASM_RUNTIME', env['WISP_WASMTIME']),'run',build/'app.wasm'])
    test('actual Wasm total_cmp feature probe',result.stdout.strip()=='42' and result.stderr=='',result.stdout.strip())
    shutil.copyfile(build/'report.json',out/'feature-probe-receipt.json')
    shutil.copyfile(build/'app.wasm',out/'feature-probe.wasm')


def compile_cli(receipt,build,out,env,execute,test):
    last=next(r for r in reversed(receipt['executions']) if r['kind']=='compiler')
    original=last['argv'];index=original.index(last['program'])
    prefix=[];i=0
    while i<index:
        if original[i]=='--env' and original[i+1].startswith('WISP_WASM_PROC_MACRO_LOG='):
            i+=2;continue
        prefix.append(original[i]);i+=1
    sysroot=original[original.index('--sysroot')+1]
    libs=build/'lib/runtime'
    library=list(libs.glob('libts_goport-*.rlib'))
    if len(library)!=1:raise RuntimeError('expected one target ts_goport library')
    target=build/'tsc.wasm'
    argv=[*prefix,'--dir',str(HERE),last['program'],str(HERE/'cli.rs'),
          '--crate-name','ts_rust_cli','--crate-type','bin','--sysroot',sysroot,
          '--target','wasm32-wasip1','--edition','2024','-Cpanic=abort','-Copt-level=1',
          '-Clink-arg=-zstack-size=33554432','-Ldependency='+str(libs),
          '--extern','ts_goport='+str(library[0]),'-o',str(target)]
    execute('compile-cli',argv)
    shutil.copyfile(target,out/'tsc.wasm')
    write_json(out/'cli-receipt.json',dict(sourceSha256=digest(HERE/'cli.rs'),
        compilerSha256=last['sha256'],argv=argv,artifactSha256=digest(target),
        dependencies=[dict(path=str(p),sha256=digest(p)) for p in sorted(libs.glob('*.rlib'))],
        nativeCompilerUsed=False))
    project=out/'cli-project';project.mkdir(exist_ok=True)
    (project/'tsconfig.json').write_text('{"compilerOptions":{"strict":true,"target":"es2022","module":"esnext","types":[],"outDir":"out","declaration":true},"files":["a.ts"]}')
    (project/'a.ts').write_text('export const answer: number = 42;\n')
    invoke=[env['WISP_WASMTIME'],'run','-O','opt-level=0','-Wmax-wasm-stack=16777216','-Wasync-stack-size=33554432',
            '--dir',str(project)+'::/workspace','--env','TS_RUST_CWD=/workspace',out/'tsc.wasm']
    version=execute('cli-version',[*invoke,'--version'])
    report_version=version.stdout.strip()
    test('direct Wasmtime CLI version',report_version.startswith('Version '),report_version)
    execute('cli-project',[*invoke,'-p','/workspace'])
    test('direct Wasmtime CLI emits JavaScript', (project/'out/a.js').read_text()=='export const answer = 42;\n')
    test('direct Wasmtime CLI emits declarations', (project/'out/a.d.ts').read_text()=='export declare const answer: number;\n')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--offline',action='store_true')
    parser.add_argument('--compiler-out',type=Path,default=ROOT/'build/ts-rust/wasm-v4',help='stable checked guest compiler output cache; may be on tmpfs')
    args=parser.parse_args()
    spec=json.loads((HERE/'source.json').read_text())
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    report=dict(schemaVersion=1,name='ts-rust',version=spec['version'],status='blocked',tests=[],commands=[],artifacts=[],blockers=[],
                scope='Complete upstream ts_wasm compiler, original Node/browser API, Wasmtime filesystem host and Rust target libraries',
                componentModel=False,wispLibraryPackaged=False,fullyWasmHostedBuild=False,
                limitations=['Custom ts_host filesystem imports require the included Wasmtime host or upstream JS API. This is a core Wasm package, with no WIT Component or generated Wisp library claimed.',
                             'Upstream requires a fresh instance for each compiler request; watch, profiling and JSON diagnostics with build mode are unsupported.',
                             'The upstream protected Go/Query/Hono acceptance suites and browser runtimes are not validated by this package.'])
    write_json(out/'report.json',report)
    cache=ROOT/'.cache/ts-rust';cache.mkdir(exist_ok=True)
    env,attempts=native_guards(out,environment())
    attempts.touch(exist_ok=True)
    cargo=shutil.which('cargo')
    if not cargo:raise RuntimeError('native Cargo metadata resolver missing')
    compiler=Path(env['WISP_RUST']);runner=compiler/'scripts/runner.py'
    compatibility=json.loads((HERE/'compiler-compatibility.json').read_text())
    lock=None
    def execute(label,argv,timeout=1800):
        return run(argv,out=out,label=label,report=report,env=env,timeout=timeout)
    def test(name,passed,observed=None):
        report['tests'].append(dict(name=name,passed=bool(passed),observed=observed));write_json(out/'report.json',report)
        if not passed:raise RuntimeError(name+': '+str(observed))
    try:
        recipe_inputs={p.relative_to(HERE).as_posix():digest(p) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and 'evidence' not in p.relative_to(HERE).parts}
        write_json(out/'recipe-inputs.json',recipe_inputs)
        runner_sha = digest(runner)
        test('pinned Rust runner compatibility',
             runner_sha in (compatibility['runnerSha256'], compatibility['upstreamRunnerSha256']),
             runner_sha)
        toolchain=json.loads((compiler/'toolchain.json').read_text())
        test('Wasmtime-hosted Rust 1.99.1',toolchain['rustVersion']=='1.99.1' and toolchain['compilerHost']=='wasm32-wasip3')
        archive=fetch(spec,cache,args.offline)
        source,files=upstream(archive,cache,spec)
        test('exact upstream release source and lockfile',True,dict(commit=spec['commit'],files=len(files),sha256=spec['sha256']))
        vendored,crate_archives=vendor(spec,cache,args.offline)
        write_json(out/'source-files.json',files)
        lock=(ROOT/'.cache/compiler-memory.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX)
        resources=dict(diskFreeBytes=shutil.disk_usage(ROOT).free,memory=Path('/proc/meminfo').read_text())
        write_json(out/'resources.json',resources)
        if resources['diskFreeBytes']<100*1024*1024:raise RuntimeError('less than 100 MiB free for compiler outputs')
        verify_total_cmp(compiler,out,cargo,env,execute,test)
        build=args.compiler_out.resolve()
        argv=[sys.executable,'-I',runner,'build','--manifest-path',source/'crates/ts_wasm/Cargo.toml','--crate-type','cdylib','--entry-path',source/'crates/ts_wasm/src/lib.rs',
              '--out-dir',build,'--report',build/'report.json','--vendor-dir',vendored,'--cargo',cargo,'--offline','--timeout','1800']
        if (build/'report.json').is_file():argv.append('--resume')
        execute('compile',argv,timeout=7200)
        receipt=json.loads((build/'report.json').read_text())
        module=Path(receipt['artifact']['path'])
        test('compiled artifact matches guest receipt',digest(module)==receipt['artifact']['sha256'])
        shutil.copyfile(module,out/'ts_rust.wasm')
        compile_cli(receipt,build,out,env,execute,test)
        shutil.copyfile(build/'report.json',out/'compiler-receipt.json')
        shutil.copyfile(build/'metadata.json',out/'cargo-metadata.json')
        shutil.copyfile(build/'resume-state.json',out/'source-snapshot.json')
        shutil.copytree(build/'logs',out/'compiler-logs',dirs_exist_ok=True)
        libraries=library_archive(build/'lib',out/'rust-libraries.tar.gz')
        write_json(out/'rust-library-inputs.json',libraries)
        test('compressed target libraries retain exact compiler outputs',True,len(libraries))
        shutil.copytree(build/'build-scripts',out/'build-scripts',dirs_exist_ok=True)
        if (build/'macro-traces').is_dir():shutil.copytree(build/'macro-traces',out/'macro-traces',dirs_exist_ok=True)
        shutil.copyfile(compiler/'toolchain.json',out/'rust-toolchain.json')
        (out/'compiler').mkdir(exist_ok=True);shutil.copyfile(runner,out/'compiler/runner.py')
        notices=copy_notices(source,vendored,compiler,out)
        staged=out/'npm';shutil.copytree(source/'npm/wasm',staged,dirs_exist_ok=True)
        shutil.copyfile(module,staged/'ts_rust.wasm')
        shutil.copytree(out/'notices',staged/'notices',dirs_exist_ok=True)
        npm=json.loads((staged/'package.json').read_text())
        npm['files']=[*npm['files'],'notices/'];write_json(staged/'package.json',npm)
        write_json(out/'npm-adaptation.json',dict(change='Add complete upstream, dependency and Rust runtime notices to the publish file list',originalPackageJsonSha256=digest(source/'npm/wasm/package.json'),modifiedPackageJsonSha256=digest(staged/'package.json'),upstreamRuntimeFilesUnchanged=True))
        upstream_tests=execute('upstream-node-tests',[env['WISP_NODE'],staged/'test/tsc.test.mjs'])
        import re
        counts={name:int(value) for name,value in re.findall(r'^(?:#|ℹ) (tests|pass|fail|skipped) ([0-9]+)',upstream_tests.stdout,re.MULTILINE)}
        test('all 15 original upstream Node tests',counts.get('tests')==15 and counts.get('pass')==15 and counts.get('fail')==0 and counts.get('skipped')==0,counts)
        execute('node-caller-input-tests',[env['WISP_NODE'],HERE/'smoke.mjs',staged/'node.js',HERE/'runtime-cases.json',out/'node-observations.json'])
        observed=json.loads((out/'node-observations.json').read_text())
        test('caller-supplied Node projects and fresh-instance requests',observed['errorCount']==0 and observed['passedRequestCount']==observed['requestCount']==47,
             {key:observed[key] for key in ['caseCount','repeatCycles','requestCount','completedRequestCount','passedRequestCount','errorCount']})
        execute('wasmtime-host-tests',[sys.executable,HERE/'verify_wasmtime.py','--module',out/'ts_rust.wasm','--node-observations',out/'node-observations.json','--out',out/'wasmtime-observations.json'])
        test('Wasmtime caller projects agree with upstream Node API',True,json.loads((out/'wasmtime-observations.json').read_text()).get('summary'))
        for filename in ['wasmtime_host.py','verify_wasmtime.py','runtime-cases.json','smoke.mjs','cli.rs','README.md','host-contract.md']:
            shutil.copyfile(HERE/filename,out/filename)
        target=out/'ts-rust-wasm.tgz';npm_archive(staged,target)
        with tarfile.open(target) as tar:
            for item in notices:
                name='package/notices/'+item['path'];payload=tar.extractfile(name).read()
                if hashlib.sha256(payload).hexdigest()!=item['sha256']:raise RuntimeError('npm notice mismatch: '+name)
        test('npm archive contains every exact notice',True,len(notices))
        test('no native compiler fallback',not attempts.exists() or attempts.read_text()=='')
        (out/'source').mkdir(exist_ok=True);shutil.copyfile(archive,out/'source'/archive.name)
        for r,a in zip(spec['crates'],crate_archives):
            # Archive checksums are sufficient for unused platform dependencies;
            # retain every locked compressed input to allow offline reproduction.
            shutil.copyfile(a,out/'source'/a.name)
        report.update(status='passed',fullyWasmHostedBuild=True,upstreamRuntimeMilestone=True,publicApiValidated=True)
    except Exception as error:
        report['blockers'].append(str(error));print(error,file=sys.stderr)
    finally:
        if lock is not None:lock.close()
        for name in ['source.json','compiler-compatibility.json','dependency-patches.json','README.md']:
            if (HERE/name).is_file():shutil.copyfile(HERE/name,out/name)
        report['artifacts']=[artifact(out,p) for p in sorted(out.rglob('*')) if p.is_file() and p.name!='report.json' and ('native-guards' not in p.parts or p.name=='attempts.log')]
        write_json(out/'report.json',report)
        print('ts-rust: '+report['status']+'; '+str(out/'report.json'))
    return 0 if report['status']=='passed' else 1

if __name__=='__main__':raise SystemExit(main())
