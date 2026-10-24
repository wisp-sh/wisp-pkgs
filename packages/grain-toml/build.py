#!/usr/bin/env python3
from support import *
def main():
    r=Recipe()
    try:
        src=r.prepare();r.notices(['grain'])
        # The upstream Set import has the wrong case on Linux.
        toml=src/'Toml.gr';toml.write_text(toml.read_text().replace('from "Set" include Set','from "set" include Set'))
        # Only imported .gr files compile. Upstream tests remain in the source snapshot.
        for name in ['ScalarText.gr','Wrapper.gr']:shutil.copyfile(HERE/name,src/name)
        r.receipt(inputs=[{'path':str(f.relative_to(src)),'sha256':digest(f)} for f in sorted(src.rglob('*.gr'))],compilerManifest=digest(BT/'grain/dist/manifest.json'),heapAdapter={'path':'ScalarText.gr','sha256':digest(HERE/'ScalarText.gr'),'strings':'Grain managed roots, Unicode scalar input/output; TOML collections converted recursively to stdlib JSON'})
        cache=BT/'grain/.cache/verification'
        if not (r.out/'component.wasm').exists():
            r.run('compile-grain',[sys.executable,BT/'grain/compile.py',src/'Wrapper.gr','--project-root',src,'--component','--wit',HERE/'package.wit','--cache-dir',cache,'--timeout','1500','-o',r.out/'component.wasm'],heavy=True,timeout=1530)
        r.compiled()
        label='upstream arrays, nested tables, Unicode and malformed input assertions'
        previous=next((t for t in r.previousReport.get('tests',[]) if t['name']==label and t['passed']),None)
        if previous and r.previousReceipt and r.previousReceipt.get('componentOutput',{}).get('sha256')==digest(r.out/'component.wasm'):
            r.test(label,True,{'reusedFromIdenticalComponent':digest(r.out/'component.wasm')})
        else:
            r.run('upstream-selftests',[r.env['WISP_WASMTIME'],'run','--invoke','selftest()',r.out/'component.wasm'],heavy=True)
            r.test(label,True)
        r.pack();r.report['status']='passed'
    except Exception as e:return r.finish(e)
    return r.finish()
if __name__=='__main__':raise SystemExit(main())
