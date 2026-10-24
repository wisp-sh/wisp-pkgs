from pathlib import Path
import json,os,sys
sys.path.insert(0,os.environ.get('WISP_WASMTIME_PYTHON','/home/luap/vise/.tools/shared-hosts/wasmtime-python-49.0.0'))
import wasmtime
from wasmtime.component import Component,Linker
c=wasmtime.Config();c.wasm_component_model=True;c.wasm_exceptions=True;c.cranelift_opt_level='none';c.cache=True;c.parallel_compilation=False
e=wasmtime.Engine(c);store=wasmtime.Store(e);w=wasmtime.WasiConfig();store.set_wasi(w)
component=Component.from_file(e,sys.argv[1]);linker=Linker(e);linker.add_wasip2();instance=linker.instantiate(store,component)
def call(name,*args):
 f=instance.get_func(store,name);r=f(store,*args);f.post_return(store);return r
assert call('selftest')==1
for round in range(8):
 call('reset');h=call('listnew');empty=h
 for i in range(150):h=call('listadd',h,i-77)
 assert call('listsize',empty)==0 and call('listsize',h)==150
 changed=call('listset',h,99,1234+round)
 assert call('listget',h,99)==22 and call('listget',changed,99)==1234+round
 m=call('mapnew');em=m
 for i in range(120):m=call('mapput',m,i*32,-i-round)
 changed=call('mapput',m,64,42);removed=call('mapremove',changed,32)
 assert call('mapsize',em)==0 and call('mapsize',m)==120
 assert call('mapget',m,64)==-2-round and call('mapget',changed,64)==42
 assert call('maphas',removed,32)==0 and call('maphas',changed,32)==1
 assert call('listadd',-1,0)==-1 and call('listset',h,150,0)==-1
print(json.dumps({'passed':True,'actualComponent':True,'callerSuppliedIntegers':True,'snapshots':True,'builders':True,'repeatedCalls':True}))
