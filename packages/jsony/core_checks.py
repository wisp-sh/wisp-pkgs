#!/usr/bin/env python3
"""Exercise the real JSON core ABI independently of component packaging."""
import json
import os
from pathlib import Path
import struct
import sys
sys.path.insert(0,os.environ.get('WISP_WASMTIME_PYTHON',str(Path.home()/'vise/.tools/shared-hosts/wasmtime-python-49.0.0')))
import wasmtime
config=wasmtime.Config();config.cranelift_opt_level='none';config.cache=True
engine=wasmtime.Engine(config);store=wasmtime.Store(engine)
wasi=wasmtime.WasiConfig();store.set_wasi(wasi)
linker=wasmtime.Linker(engine);linker.define_wasi()
instance=linker.instantiate(store,wasmtime.Module.from_file(engine,sys.argv[1]));e=instance.exports(store)
e['_initialize'](store)
def call(name,text):
 data=text.encode();p=e['cabi_realloc'](store,0,0,1,len(data));e['memory'].write(store,data,p)
 area=e[name](store,p,len(data));pointer,length=struct.unpack('<II',e['memory'].read(store,area,area+8))
 return json.loads(bytes(e['memory'].read(store,pointer,pointer+length)).decode())
for i in range(120):
 expected={'name':'λ 世界 🦀 '+str(i),'values':[20,22,-i],'enabled':True}
 assert call('typed-roundtrip',json.dumps(expected,ensure_ascii=False))==expected
 assert call('roundtrip','{"nested":[null,false,"\\uD83E\\uDD80"]}')=={'nested':[None,False,'🦀']}
 assert 'error' in call('roundtrip','{')
print(json.dumps({'passed':True,'calls':360,'callerSuppliedText':True,'unicode':True,'errorsAndRecovery':True}))
