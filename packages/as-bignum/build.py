#!/usr/bin/env python3
"""Build upstream wide arithmetic with Wasmtime-hosted AssemblyScript/Binaryen."""
import argparse,json,os,shutil,sys
from pathlib import Path
from recipe_support import ROOT,PACKAGE,artifact,digest,environment,native_guards,run,memory_lock,sources,notices,package_library,write_json

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,default=ROOT/'out/round2/as-bignum');p.add_argument('--offline',action='store_true');p.add_argument('--reuse-component',action='store_true');args=p.parse_args()
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    report={'schemaVersion':1,'name':'as-bignum','version':'0.3.1','status':'blocked','artifacts':[],'tests':[],'blockers':[],'commands':[],'fullyWasmHostedBuild':True};
    if args.reuse_component and (out/'report.json').exists():
        previous=json.loads((out/'report.json').read_text());report['commands']=previous.get('commands',[]);report['resourceChecks']=previous.get('resourceChecks',[])
    write_json(out/'report.json',report)
    try:
        spec,src,upstream=sources(args.offline);report['source']=spec
        shutil.copyfile(PACKAGE/'entry.ts',src/'entry.ts')
        env,attempts=native_guards(out,environment());attempts.touch(exist_ok=True);tools=Path(env['WISP_BUILDTOOLS_ROOT']);sys.path.insert(0,str(tools))
        import wasm_tools
        os.environ.update({k:v for k,v in env.items() if k.startswith('WISP_')})
        def guest(*args):
            command=wasm_tools.command(*args);command[2:2]=['-O','opt-level=0'];return command
        if not args.reuse_component:
            run([sys.executable,tools/'assemblyscript/compile.py',src/'entry.ts','-o',out/'core.wasm','-O','0'],out=out,label='compile',report=report,env=env,timeout=900)
            inputs=[{'path':str(x),'sha256':digest(x)} for x in [src/'entry.ts',*sorted((upstream/'assembly').rglob('*.ts'))]]
            manifest=tools/'assemblyscript/dist/manifest.json'
            receipt={'schemaVersion':1,'source':spec,'inputs':inputs,'compilerManifestSha256':digest(manifest),'compilerManifest':json.loads(manifest.read_text()),'compilerRunnerSha256':digest(tools/'assemblyscript/src/runtime.py'),'fullyWasmHostedBuild':True,'stages':['upstream AssemblyScript Wasm parser/typechecker/compiler','upstream Binaryen Wasm backend','WASI wasm-tools component embed/new/validate'],'output':{'sha256':digest(out/'core.wasm'),'bytes':(out/'core.wasm').stat().st_size}}
            write_json(out/'compiler-receipt.json',receipt)
            run(guest('component','embed',PACKAGE/'world.wit',out/'core.wasm','--world','bignum','-o',out/'embedded.wasm'),out=out,label='embed',report=report,env=env)
            run(guest('component','new',out/'embedded.wasm','-o',out/'component.wasm'),out=out,label='link',report=report,env=env)
            run(guest('validate',out/'component.wasm'),out=out,label='validate',report=report,env=env)
        receipt=json.loads((out/'compiler-receipt.json').read_text())
        if receipt['output']['sha256']!=digest(out/'core.wasm'):raise ValueError('core receipt mismatch')
        for item in receipt['inputs']:
            if digest(Path(item['path']))!=item['sha256']:raise ValueError('compiler input changed')
        with memory_lock():
            mask=(1<<64)-1;full=(1<<128)-1
            cases=[('carry',0,mask,0,1,0,(0,1)),('borrow',1,0,1,1,0,(mask,0)),('wide-multiply',2,0,1,3,0,(0,3)),('divide',3,15,3,3,0,(5,1)),('remainder',4,15,3,3,0,(0,0)),('left-shift',5,1,0,65,0,(0,2)),('right-shift',6,0,2,65,0,(1,0)),('wrapping',0,mask,mask,1,0,(0,0))]
            def invoke(expr,label,check=True):return run([env['WISP_WASMTIME'],'run','-C','cache=y','-O','opt-level=0','--invoke',expr,out/'component.wasm'],out=out,label=label,report=report,env=env,check=check)
            for name,op,al,ah,bl,bh,expected in cases:
                actual=invoke(f'calculate({op}, {al}, {ah}, {bl}, {bh})','test-'+name).stdout.strip()
                if actual!=f'({expected[0]}, {expected[1]})':raise ValueError(f'{name}: {actual}')
                report['tests'].append({'name':name,'passed':True})
            for name,expr,expected in [('checked-success','checked(2, 17, 0, 19, 0)','(323, 0)'),('parse-max',f'parse("{full}")',f'({mask}, {mask})'),('decimal-max',f'decimal({mask}, {mask})',json.dumps(str(full)))]:
                actual=invoke(expr,'test-'+name).stdout.strip()
                if actual!=expected:raise ValueError(name+': '+actual)
                report['tests'].append({'name':name,'passed':True})
            for name,expr in [('checked-overflow',f'checked(0, {mask}, {mask}, 1, 0)'),('checked-underflow','checked(1, 0, 0, 1, 0)'),('divide-zero','calculate(3, 1, 0, 0, 0)')]:
                result=invoke(expr,'test-'+name,False)
                if not result.returncode or 'unreachable' not in result.stderr:raise ValueError(name+' did not trap as expected')
                report['tests'].append({'name':name,'passed':True})
        if attempts.exists() and attempts.read_text():raise ValueError('native compiler invoked')
        report['tests'].append({'name':'native compiler guard','passed':True})
        notices(out,upstream)
        for name in ['source.json','entry.ts','world.wit','README.md']:shutil.copyfile(PACKAGE/name,out/name)
        package_library(out,report,environment());report['status']='passed'
    except (Exception,KeyboardInterrupt) as error:report['blockers'].append({'stage':'build-or-test','message':str(error) or type(error).__name__});print(error,file=sys.stderr)
    report['artifacts']=[artifact(out,p) for p in sorted(out.rglob('*')) if p.is_file() and ('native-guards' not in p.parts or p.name=='attempts.log') and p.name!='report.json']
    write_json(out/'report.json',report);print(report['status'],report['name']);return 0 if report['status']=='passed' else 1
if __name__=='__main__':raise SystemExit(main())
