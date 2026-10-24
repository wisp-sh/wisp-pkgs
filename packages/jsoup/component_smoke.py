"""Call the actual Component with arbitrary Unicode input, independently of JCO."""
from pathlib import Path
import json,os,sys
sys.path.insert(0,os.environ.get('WISP_WASMTIME_PYTHON','/home/luap/vise/.tools/shared-hosts/wasmtime-python-49.0.0'))
import wasmtime
from wasmtime.component import Component,Linker
config=wasmtime.Config();config.wasm_component_model=True;config.wasm_exceptions=True;config.cranelift_opt_level='none';config.cache=True
engine=wasmtime.Engine(config);store=wasmtime.Store(engine)
wasi=wasmtime.WasiConfig();wasi.inherit_stdout();wasi.inherit_stderr();store.set_wasi(wasi)
component=Component.from_file(engine,sys.argv[1]);linker=Linker(engine);linker.add_wasip2();instance=linker.instantiate(store,component)
def call(name,*args):
    f=instance.get_func(store,name);result=f(store,*args);f.post_return(store);return result
def input(slot,text):
    assert call('reset',slot)==0
    for ch in text:assert call('push',slot,ord(ch))==0
def output():return ''.join(chr(call('codepoint',i)) for i in range(call('length')))
for n in range(30):
    input(0,f'<ul><li class=x>λ &amp; 世界<li>skip<li class=x>🌾 {n}</ul>');input(1,'ul > li.x')
    assert call('select')==2;assert output()==f'λ & 世界\n🌾 {n}'
    input(1,'li:nth-child(2)');assert call('select')==1;assert output()=='skip'
    input(1,'missing');assert call('select')==0 and output()==''
empty_text_cases=[
    ('leading','<p></p><p>x</p>',2,'\nx'),
    ('middle','<p>a</p><p></p><p>b</p>',3,'a\n\nb'),
    ('trailing','<p>x</p><p></p>',2,'x\n'),
    ('all-empty','<p></p><p></p>',2,'\n'),
]
for _ in range(2):
    for name,html,count,text in empty_text_cases:
        input(0,html);input(1,'p')
        assert call('select')==count,(name,'match count')
        assert output()==text,(name,repr(output()),repr(text))
input(1,'[');assert call('select')==-1 and output()
assert call('push',0,0xd800)==-1 and call('codepoint',-1)==-1
print(json.dumps({'passed':True,'actualComponent':True,'callerSuppliedText':True,'repeatedSelections':98,'unicode':True,'errors':True,'emptyTextMatches':[case[0] for case in empty_text_cases],'emptyTextRepetitions':2}))
