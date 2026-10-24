#!/usr/bin/env python3
from support import *
def main():
    r=Recipe()
    try:
        src=r.prepare();r.notices(['kotlin','jvm','teavm'])
        from jvm.runner import command
        from kotlin.compile import verified_dist
        from teavm.compile import verified_dist as backend_dist
        dist,km=verified_dist();back,bm=backend_dist();version=km['version']
        shutil.copyfile(HERE/'PortableMutableMap.kt',src/'core/commonMain/src/internal/PortableMutableMap.kt')
        for name in ['implementations/immutableMap/PersistentHashMapBuilder.kt','implementations/persistentOrderedMap/PersistentOrderedMapBuilder.kt']:
            p=src/'core/commonMain/src'/name
            p.write_text(p.read_text().replace('import kotlinx.collections.immutable.PersistentMap','import kotlinx.collections.immutable.internal.PortableMutableMap as AbstractMutableMap\nimport kotlinx.collections.immutable.PersistentMap'))
        common=sorted((src/'core/commonMain/src').rglob('*.kt'));files=common+sorted((src/'core/jvmMain/src').rglob('*.kt'))
        shutil.copyfile(HERE/'Wrapper.kt',src/'Wrapper.kt');files.append(src/'Wrapper.kt')
        (r.cache/'tmp').mkdir(exist_ok=True)
        cp=f'/runtime/boot.jar:/frontend/jars/kotlin-stdlib-{version}.jar:/backend/jars/teavm-interop-{bm["version"]}.jar'
        args=['-no-stdlib','-no-reflect','-no-jdk','-Xuse-fast-jar-file-system=false','-jvm-target','17','-Xmulti-platform','-Xcommon-sources='+','.join('/project/'+str(f.relative_to(src)) for f in common),'-classpath',cp,'-d','/output/classes',*['/project/'+str(f.relative_to(src)) for f in files]]
        jars=sorted((dist/'jars').glob('*.jar'))
        cmd=command('org.jetbrains.kotlin.cli.jvm.K2JVMCompiler',jars,mounts={dist:'/frontend',back:'/backend',src:'/project',r.out:'/output',r.cache/'tmp':'/tmp'},arguments=args,properties={'java.awt.headless':'true','kotlin.colors.enabled':'false','user.dir':'/project','org.jetbrains.kotlin.cliMessageRenderer':'FullPath'})
        from jvm.heap import derive
        guest,heap_record=derive(768)
        cmd[cmd.index(str(BT/'jvm/dist/jvm.wasm'))]=str(guest)
        write_json(r.out/'jvm-heap-derivation.json',heap_record)
        r.receipt(jvmHeapDerivation=heap_record,compilerCommand=cmd,inputs=[{'path':str(f.relative_to(src)),'sha256':digest(f)} for f in files],compilerManifests={n:digest(BT/n/'dist/manifest.json') for n in ['kotlin','jvm','teavm']})
        if not (r.out/'classes/WrapperKt.class').exists():r.run('compile-kotlin',cmd,heavy=True,timeout=1800)
        r.compiled()
        label='persistent collections upstream mutation and snapshot tests in guest JVM'
        if not r.reuse_test(label):
            text,_=r.run('guest-jvm-runtime',command('WrapperKt',[r.out/'classes',dist/f'jars/kotlin-stdlib-{version}.jar'],arguments=['--selftest']),heavy=True)
            r.test(label,text.count('PASS ')==3,text)
        if not (r.out/'component.wasm').exists():r.run('teavm-component',[sys.executable,BT/'teavm/compile.py',r.out/'classes','--main','WrapperKt','--classpath',dist/f'jars/kotlin-stdlib-{version}.jar','--component','--wit',HERE/'package.wit','-o',r.out/'component.wasm','--timeout','1800'],heavy=True,timeout=1830)
        name='caller-supplied persistent list and map operations through actual Component'
        old=next((t for t in r.previousReport.get('tests',[]) if t['name']==name and t['passed']),None)
        if old and r.previousReceipt.get('componentOutput',{}).get('sha256')==digest(r.out/'component.wasm'):
            r.test(name,True,{'reusedFromIdenticalComponent':digest(r.out/'component.wasm')})
        else:
            r.run('component-api',[sys.executable,HERE/'component_smoke.py',r.out/'component.wasm'],heavy=True)
            r.test(name,True)
        r.pack();r.report['status']='passed'
    except Exception as e:return r.finish(e)
    return r.finish()
if __name__=='__main__':raise SystemExit(main())
