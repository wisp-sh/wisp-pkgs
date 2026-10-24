#!/usr/bin/env python3
from support import *
def main():
    r=Recipe()
    try:
        src=r.prepare(); r.notices(['java','jvm','teavm'])
        # Full JDK API is compile-time data; TeaVM removes unreachable network and XML code.
        from jvm.runner import command
        from java.compile import verified_dist
        from teavm.compile import verified_dist as backend_dist
        dist,_=verified_dist(); back,bm=backend_dist()
        files=sorted((src/'src/main/java').rglob('*.java'))
        sources=src/'wrapper';sources.mkdir()
        shutil.copyfile(HERE/'Wrapper.java',sources/'Wrapper.java')
        # Nullability annotations carry no runtime behavior. Pin their actual source dependency too.
        dep=r.source['dependencies'][0]; jar=r.fetch(dep)
        annotations=sources/'annotations';annotations.mkdir()
        with zipfile.ZipFile(jar) as z:
            for n in z.namelist():
                if n.endswith('.java') and not n.endswith('module-info.java'):
                    path=annotations/n;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(z.read(n))
                if n.endswith('LICENSE'): (r.out/'licenses/jspecify.txt').write_bytes(z.read(n))
        headers=[f.read_text().split('*/',1)[0]+'*/' for f in sorted(annotations.rglob('*.java'))]
        (r.out/'licenses/jspecify.txt').write_text('JSpecify 0.3.0 annotation sources, Apache-2.0. Full terms in teavm__APACHE-2.0.txt.\n\n'+'\n\n'.join(headers)+'\n')
        files+=sorted(sources.rglob('*.java'))
        cp=f'/runtime/boot.jar:/backend/jars/teavm-interop-{bm["version"]}.jar'
        cmd=command('wisp.java.EcjMain',[dist/'launcher',dist/'ecj.jar'],mounts={dist:'/frontend',back:'/backend',src:'/project',r.out:'/output'},arguments=['/output/classes',cp,'8','/frontend/messages.properties',*['/project/'+str(f.relative_to(src)) for f in files]])
        r.receipt(compilerCommand=cmd,inputs=[{'path':str(f.relative_to(src)),'sha256':digest(f)} for f in files],compilerManifests={n:digest(BT/n/'dist/manifest.json') for n in ['java','jvm','teavm']})
        if not (r.out/'classes/Wrapper.class').exists():r.run('compile-ecj',cmd,heavy=True)
        r.compiled()
        label='upstream HTML parser and CSS selection in guest JVM'
        if not r.reuse_test(label):
            cmd=command('Wrapper',[r.out/'classes'],arguments=['--selftest'])
            text,_=r.run('guest-jvm-runtime',cmd,heavy=True)
            r.test(label,text.count('PASS ')==4,text)
        if not (r.out/'component.wasm').exists():r.run('teavm-component',[sys.executable,BT/'teavm/compile.py',r.out/'classes','--main','Wrapper','--component','--wit',HERE/'package.wit','-o',r.out/'component.wasm','--timeout','1500'],heavy=True,timeout=1530)
        name='caller-supplied HTML and CSS through actual Component'
        old=next((t for t in r.previousReport.get('tests',[]) if t['name']==name and t['passed']),None)
        test_hash=digest(HERE/'component_smoke.py')
        if old and isinstance(old.get('observed'),dict) and old['observed'].get('testScriptSha256')==test_hash and r.previousReceipt.get('componentOutput',{}).get('sha256')==digest(r.out/'component.wasm'):
            r.test(name,True,{**old['observed'],'reusedFromIdenticalComponent':digest(r.out/'component.wasm')})
        else:
            text,_=r.run('component-api',[sys.executable,HERE/'component_smoke.py',r.out/'component.wasm'],heavy=True)
            r.test(name,True,{**json.loads(text.strip().splitlines()[-1]),'testScriptSha256':test_hash})
        r.pack();r.report['status']='passed'
    except Exception as e:return r.finish(e)
    return r.finish()
if __name__=='__main__':raise SystemExit(main())
