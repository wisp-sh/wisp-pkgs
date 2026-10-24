#!/usr/bin/env python3
"""Exercise the real Python package in one Wasmtime Component instance.

The caller holds compiler-memory.lock. Native Python only drives the host API;
application source, imports and compilation remain inside CPython Wasm.
"""
import argparse,json,os,re,sys
from pathlib import Path
sys.path.insert(0,os.environ['WISP_WASMTIME_PYTHON'])
import wasmtime
from wasmtime.component import Component,Linker

p=argparse.ArgumentParser();p.add_argument('component',type=Path);p.add_argument('--out',type=Path,required=True);args=p.parse_args()
config=wasmtime.Config();config.cache=True;config.parallel_compilation=False;config.cranelift_opt_level='none';config.wasm_component_model=True
engine=wasmtime.Engine(config);store=wasmtime.Store(engine);store.set_wasi(wasmtime.WasiConfig())
component=Component.from_file(engine,args.component);linker=Linker(engine);linker.add_wasip2();instance=linker.instantiate(store,component)
api=instance.get_export_index(store,'wisp:python-strings/api@0.1.0');assert api is not None
transform=instance.get_func(store,instance.get_export_index(store,'transform',api));info=instance.get_func(store,instance.get_export_index(store,'runtime-info',api))
runtime=info(store);info.post_return(store);assert 'platform=wasi' in runtime
results=[{'name':'guest CPython runtime identity','passed':True,'actual':runtime}]
def save():
    pending=args.out.with_suffix(args.out.suffix+'.tmp');pending.write_text(json.dumps(results,indent=2,ensure_ascii=False)+'\n');pending.replace(args.out)
save()
def invoke(value):
    result=transform(store,value);transform.post_return(store);return result
for value in ['not json','{"text":42}','{"text":"x","extensions":["unknown"]}']:
    result=invoke(value);assert result.tag=='err',result
results.append({'name':'same-instance WIT errors','passed':True});save()
for i in range(100):
    result=invoke(json.dumps({'text':f'Hello **世界-{i}** 🦀'},ensure_ascii=False))
    assert result.tag=='ok' and result.payload==f'<p>Hello <strong>世界-{i}</strong> 🦀</p>',result
results.append({'name':'100 caller-supplied Unicode renders after errors in one instance','passed':True});save()
cases=[('tables','| a | b |\n|---|---|\n| 1 | 2 |',r'<table>'),('fenced_code','```js\nx\n```',r'<pre><code class="language-js">x'),('sane_lists','1. a\n2. b',r'<ol>'),('nl2br','a\nb',r'<br />'),('smarty','"hello"',r'&ldquo;hello&rdquo;'),('md_in_html','<div markdown="1">\n**x**\n</div>',r'<strong>x</strong>'),('def_list','Term\n: definition',r'<dl>'),('abbr','*[HTML]: Hyper Text Markup Language\n\nHTML',r'<abbr title='),('footnotes','word[^1]\n\n[^1]: note',r'footnote'),('attr_list','hello\n{: #sample}',r'id="sample"'),('toc','# Heading',r'id="heading"')]
for extension,text,pattern in cases:
    result=invoke(json.dumps({'text':text,'extensions':[extension]}));assert result.tag=='ok' and re.search(pattern,result.payload),(extension,result)
    results.append({'name':'bundled extension '+extension,'passed':True});save()
args.out.write_text(json.dumps(results,indent=2,ensure_ascii=False)+'\n');print(json.dumps({'passed':True,'tests':len(results),'repeatedCalls':100,'extensions':len(cases),'runtime':runtime},ensure_ascii=False))
