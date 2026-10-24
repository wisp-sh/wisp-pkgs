from pathlib import Path
import fcntl,json,os,sys,traceback
if os.environ.get('WISP_WASMTIME_PYTHON'):sys.path.insert(0,os.environ['WISP_WASMTIME_PYTHON'])
import wasmtime
from wasmtime.component import Component,Linker
lock_path=Path(os.environ.get('WISP_COMPILER_MEMORY_LOCK',Path(__file__).resolve().parents[2]/'.cache/compiler-memory.lock'))
lock_path.parent.mkdir(parents=True,exist_ok=True)
with lock_path.open('a') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX)
 c=wasmtime.Config();c.wasm_component_model=True;c.wasm_exceptions=True;c.cranelift_opt_level='none';c.cache=True;c.parallel_compilation=False
 e=wasmtime.Engine(c);component=Component.from_file(e,sys.argv[1]);linker=Linker(e);linker.add_wasip2()
 results=[]
 for text in ['',"a = 1\n","a = true\n","a = 'x'\n","a = [1,2]\n","[owner]\nactive = true\nage = 0\n","title = 'λ 世界 🌾 0'\nvalues = [1, 2, 3]\n[owner]\nactive = true\nage = 0\n"]:
  store=wasmtime.Store(e);w=wasmtime.WasiConfig();store.set_wasi(w);inst=linker.instantiate(store,component)
  def call(name,*args):
   f=inst.get_func(store,name);r=f(store,*args);f.post_return(store);return r
  row={'input':text}
  try:
   row['reset']=call('reset')
   for ch in text:assert call('push',ord(ch))==0
   row['status']=call('parse');row['output']=''.join(chr(call('codepoint',i)) for i in range(call('length')))
  except Exception as exc:row['error']=str(exc)
  results.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
 Path(sys.argv[2]).write_text(json.dumps(results,indent=2,ensure_ascii=False)+'\n')
