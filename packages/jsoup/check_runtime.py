from support import *
def main():
    r=Recipe()
    try:
        r.run('component-api',[sys.executable,HERE/'component_smoke.py',r.out/'component.wasm'],heavy=True)
        r.test('caller-supplied HTML and CSS through actual Component',True)
        r.report['milestones']={'componentApi':{'passed':True,'buildReport':'component.wasm.build.json'}}
        r.report['blockers']=['Wisp packaging must enable JCO --bindgen-enable-wasm-exnref; see integration-notes.json.']
    except Exception as e:return r.finish(e)
    return r.finish()
if __name__=='__main__':raise SystemExit(main())
