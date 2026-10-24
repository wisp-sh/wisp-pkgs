#!/usr/bin/env python3
"""Compile and load Python-Markdown source only in Wasmtime CPython."""
import argparse,json,os,shutil,sys,tarfile,urllib.request
from pathlib import Path
from recipe_support import ROOT,PACKAGE,artifact,digest,environment,native_guards,run,memory_lock,sources,notices,package_library,write_json

def prepare_stdlib(spec,offline,tools):
    pin=spec['stdlibSources'];cache=ROOT/'.cache/round2/python-markdown/Python-3.14.0.tar.xz'
    if not cache.exists():
        if offline:raise ValueError('offline CPython source archive missing')
        cache.write_bytes(urllib.request.urlopen(pin['url'],timeout=60).read())
    if digest(cache)!=pin['sha256']:raise ValueError('CPython source checksum mismatch')
    target=ROOT/'.cache/round2/python-markdown/stdlib-current';target.mkdir(parents=True,exist_ok=True)
    expected=[]
    with tarfile.open(cache) as tar:
        names=set(tar.getnames())
        for module in pin['selectedModules']:
            if not module or any(not part.isidentifier() for part in module.split('.')):raise ValueError('invalid stdlib module name')
            base='Python-3.14.0/Lib/'+module.replace('.','/')
            name=base+'.py' if base+'.py' in names else base+'/__init__.py'
            member=tar.getmember(name)
            if not member.isfile():raise ValueError('invalid CPython source entry')
            path=target/Path(name).relative_to('Python-3.14.0/Lib');path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(tar.extractfile(member).read());expected.append(path)
    return expected

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,default=ROOT/'out/round2/python-markdown');p.add_argument('--offline',action='store_true');p.add_argument('--reuse-component',action='store_true');args=p.parse_args()
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    report={'schemaVersion':1,'name':'python-markdown','version':'3.9.0','upstreamVersion':'3.9','status':'blocked','artifacts':[],'tests':[],'blockers':[],'commands':[],'fullyWasmHostedBuild':True};
    if args.reuse_component and (out/'report.json').exists():
        previous=json.loads((out/'report.json').read_text());report['commands']=previous.get('commands',[]);report['resourceChecks']=previous.get('resourceChecks',[])
    write_json(out/'report.json',report)
    try:
        spec,src,upstream=sources(args.offline);report['source']=spec
        baseenv=environment();tools=Path(baseenv['WISP_BUILDTOOLS_ROOT'])
        stdlib_inputs=prepare_stdlib(spec,args.offline,tools)
        # Native tools here are reusable runtime/bootstrap generation only.
        for key,value in {'WISP_WASM_TOOLS':str(tools/'wasm-tools/dist/wasm-tools.wasm'),'WISP_BOOTSTRAP_WASM_TOOLS':str(tools/'clang/.toolchains/wasm-tools-1.262.0-x86_64-linux/wasm-tools'),'WISP_WASM_OPT':str(tools/'clang/.toolchains/binaryen-version_133/bin/wasm-opt'),'WISP_WAC':str(Path(baseenv['WISP_ROOT'])/'.tools/build/wac')}.items():baseenv.setdefault(key,value)
        baseenv.update({'BINARYEN_CORES':'1','RAYON_NUM_THREADS':'1','TOKIO_WORKER_THREADS':'1'})
        if not args.reuse_component:
            if not (tools/'python/dist/strings/manifest.json').exists():
                shutil.copytree(ROOT/'.cache/round2/python-markdown/stdlib-current',tools/'python/.toolchains/stdlib-pure',dirs_exist_ok=True)
            run([sys.executable,tools/'python/bootstrap_strings.py'],out=out,label='bootstrap-strings',report=report,env=baseenv,timeout=1500)
        env,attempts=native_guards(out,baseenv);attempts.touch(exist_ok=True)
        if not args.reuse_component:
            # Only the upstream package, not test/docs tooling, enters the source map.
            package_root=src/'modules';package_root.mkdir(exist_ok=True)
            shutil.copytree(upstream/'markdown',package_root/'markdown',dirs_exist_ok=True)
            shutil.copytree(ROOT/'.cache/round2/python-markdown/stdlib-current',package_root,dirs_exist_ok=True)
            run([sys.executable,tools/'python/compile_strings.py',PACKAGE/'entry.py','--package-root',package_root,'--entry','transform','--timeout','180','-o',out/'component.wasm'],out=out,label='compile',report=report,env=env,timeout=600)
        receipt=json.loads((out/'component.wasm.build.json').read_text())
        if not receipt['fullyWasmHostedBuild'] or receipt['output']['sha256']!=digest(out/'component.wasm'):raise ValueError('compiler receipt mismatch')
        for item in receipt['inputs']:
            if digest(Path(item['path']))!=item['sha256']:raise ValueError('upstream source changed')
        with memory_lock():
            cases=[('heading',{'text':'# Hello'},'<h1>Hello</h1>'),('unicode',{'text':'Hello **世界** 🦀'},'<p>Hello <strong>世界</strong> 🦀</p>'),('inline',{'text':'*hello* `code`'},'<p><em>hello</em> <code>code</code></p>'),('raw-html',{'text':'<b>trusted</b>'},'<p><b>trusted</b></p>'),('tables',{'text':'| a | b |\n|---|---|\n| 1 | 2 |','extensions':['tables']},'<table>\n<thead>\n<tr>\n<th>a</th>\n<th>b</th>\n</tr>\n</thead>\n<tbody>\n<tr>\n<td>1</td>\n<td>2</td>\n</tr>\n</tbody>\n</table>'),('line-break',{'text':'a\nb','extensions':['nl2br']},'<p>a<br />\nb</p>')]
            for name,request,expected in cases:
                expression='transform('+json.dumps(json.dumps(request,ensure_ascii=False),ensure_ascii=False)+')'
                result=run([env['WISP_WASMTIME'],'run','-C','cache=y','-O','opt-level=0','--invoke',expression,out/'component.wasm'],out=out,label='test-'+name,report=report,env=env,timeout=180)
                actual=result.stdout.strip()
                if actual!='ok('+json.dumps(expected,ensure_ascii=False)+')':raise ValueError(f'{name}: {actual!r}')
                report['tests'].append({'name':name,'passed':True})
            for name,value in [('invalid-json','not json'),('invalid-type','{"text":42}'),('unsupported-extension','{"text":"x","extensions":["x"]}')]:
                result=run([env['WISP_WASMTIME'],'run','-C','cache=y','-O','opt-level=0','--invoke','transform('+json.dumps(value)+')',out/'component.wasm'],out=out,label='test-'+name,report=report,env=env,timeout=180)
                if not result.stdout.strip().startswith('err('):raise ValueError(name+' expected WIT error')
                report['tests'].append({'name':name,'passed':True})
        if attempts.exists() and attempts.read_text():raise ValueError('native application compiler invoked')
        report['tests'].append({'name':'native compiler guard; no native application Python execution','passed':True})
        run([sys.executable,PACKAGE/'check-component.py',out/'component.wasm','--out',out/'same-instance-tests.json'],out=out,label='same-instance',report=report,env=env,timeout=300)
        report['tests'].extend(json.loads((out/'same-instance-tests.json').read_text()))
        notices(out,upstream)
        for name in ['source.json','entry.py','world.wit','README.md']:shutil.copyfile(PACKAGE/name,out/name)
        shutil.copyfile(tools/'python/dist/strings/manifest.json',out/'compiler-bootstrap.json')
        shutil.copytree(ROOT/'.cache/round2/python-markdown/stdlib-current',out/'sources/stdlib',dirs_exist_ok=True)
        package_library(out,report,baseenv)
        run([baseenv['WISP_NODE'],PACKAGE/'check-reactor-host.mjs',out/'library/node/reactor-host.js'],out=out,label='reactor-network-denial',report=report,env=baseenv,timeout=60)
        report['tests'].append({'name':'generated Node host denies TCP, UDP, DNS and filesystem preopens','passed':True})
        report['status']='passed'
    except (Exception,KeyboardInterrupt) as error:report['blockers'].append({'stage':'build-or-test','message':str(error) or type(error).__name__});print(error,file=sys.stderr)
    report['artifacts']=[artifact(out,p) for p in sorted(out.rglob('*')) if p.is_file() and ('native-guards' not in p.parts or p.name=='attempts.log') and p.name!='report.json']
    write_json(out/'report.json',report);print(report['status'],report['name']);return 0 if report['status']=='passed' else 1
if __name__=='__main__':raise SystemExit(main())
