"""Recipe-local support, duplicated in each standalone package recipe."""
from pathlib import Path
import argparse, fcntl, hashlib, json, os, shutil, signal, subprocess, sys, tarfile, time, urllib.request, zipfile
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from package_support import checkout_root, artifact, digest, environment, native_guards, write_json
BT = Path(os.environ.get('WISP_BUILDTOOLS_ROOT', checkout_root('wisp-buildtools', 'vise-buildtools')))
sys.path.insert(0,str(BT))
class Recipe:
    def __init__(self):
        p=argparse.ArgumentParser(); p.add_argument('--out',required=True,type=Path); p.add_argument('--offline',action='store_true'); self.args=p.parse_args()
        self.out=self.args.out.resolve(); self.out.mkdir(parents=True,exist_ok=True)
        self.source=json.loads((HERE/'source.json').read_text()); self.name=self.source['name']
        receipt=self.out/'compiler-receipt.json'
        self.previousReceipt=json.loads(receipt.read_text()) if receipt.is_file() else None
        self.cache=ROOT/'.cache/round2'/self.name; self.cache.mkdir(parents=True,exist_ok=True)
        self.env,self.guard=native_guards(self.out,environment())
        self.env['WISP_TEAVM_CODEGEN_CACHE']=str(self.cache/'teavm-codegen')
        os.environ.update(self.env)
        from packaging_guards import install
        install(self.out,self.env)
        prior_report=self.out/'report.json'
        previous=json.loads(prior_report.read_text()) if prior_report.is_file() else {}
        self.previousReport=previous
        self.report={'schemaVersion':1,'name':self.name,'version':self.source['version'],'status':'blocked','artifacts':[],'tests':[],'blockers':[],'commands':previous.get('commands',[])}
        (self.out/'logs').mkdir(exist_ok=True); (self.out/'licenses').mkdir(exist_ok=True)
        shutil.copyfile(HERE/'source.json',self.out/'source.json'); shutil.copyfile(HERE/'package.wit',self.out/'package.wit')
        (self.out/'wit').mkdir(exist_ok=True);shutil.copyfile(HERE/'package.wit',self.out/'wit/package.wit')
        for path in HERE.iterdir():
            if path.suffix in {'.java','.kt','.gr'} or path.name in {'README.md','integration-notes.json'}: shutil.copyfile(path,self.out/path.name)
        if (HERE/'evidence').is_dir(): shutil.copytree(HERE/'evidence',self.out/'evidence',dirs_exist_ok=True)
        self.save()
    def save(self):write_json(self.out/'report.json',self.report)
    def fetch(self,record):
        path=self.cache/record.get('archive','source.tar.gz')
        if not path.exists():
            if self.args.offline:raise RuntimeError('offline archive missing: '+str(path))
            tmp=path.with_suffix('.download'); urllib.request.urlretrieve(record['url'],tmp)
            if digest(tmp)!=record['sha256']:raise RuntimeError('download checksum mismatch')
            tmp.replace(path)
        if digest(path)!=record['sha256']:raise RuntimeError('archive checksum mismatch: '+str(path))
        return path
    def prepare(self):
        archive=self.fetch(self.source); stage=self.cache/'build-source'
        if stage.exists():shutil.rmtree(stage)
        stage.mkdir()
        with tarfile.open(archive) as t:t.extractall(stage,filter='data')
        self.upstream=next(stage.iterdir()); return self.upstream
    def run(self,label,command,*,heavy=False,timeout=1200,check=True):
        command=[str(x) for x in command]; log=self.out/'logs'/(label+'.log'); attempt=1
        while log.exists():
            attempt+=1;log=self.out/'logs'/(label+f'.{attempt}.log')
        started=time.monotonic()
        def execute():
            with log.open('w') as f:
                f.write(json.dumps(command)+'\n'); f.flush()
                process=subprocess.Popen(command,env=self.env,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
                try:code=process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid,signal.SIGTERM)
                    try:process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid,signal.SIGKILL);process.wait()
                    f.write('\nTIMEOUT: compiler process group stopped before releasing lock\n'); return 124
            return code
        if heavy:
            with (ROOT/'.cache/compiler-memory.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                free=shutil.disk_usage(ROOT).free
                mem=Path('/proc/meminfo').read_text()
                with log.with_suffix('.resources.txt').open('w') as f:f.write(f'diskFreeBytes={free}\n'+mem)
                if free<60*1024**2:raise RuntimeError('less than 60 MiB free before compiler run')
                code=execute()
        else:code=execute()
        self.report['commands'].append({'name':label,'argv':command,'exitCode':code,'log':str(log.relative_to(self.out)),'seconds':round(time.monotonic()-started,3),'compilerLock':str(ROOT/'.cache/compiler-memory.lock') if heavy or label=='node-api-tests' else None,'lockOwner':'smoke script via flock' if label=='node-api-tests' else 'recipe' if heavy else None})
        self.save()
        if check and code:raise RuntimeError(f'{label} failed ({code}): '+log.read_text()[-5000:])
        return log.read_text().split('\n',1)[1],code
    def test(self,name,passed,observed=None):
        self.report['tests'].append({'name':name,'passed':bool(passed),'observed':observed});self.save()
        if not passed:raise RuntimeError(name+': '+str(observed))
    def reuse_test(self,name):
        item=next((t for t in self.previousReport.get('tests',[]) if t['name']==name and t['passed']),None)
        prior=self.previousReceipt
        if item and prior and prior.get('compiledOutputs') and all((self.out/p['path']).is_file() and digest(self.out/p['path'])==p['sha256'] for p in prior['compiledOutputs']):
            self.test(name,True,{'reusedFromIdenticalCompiledOutputs':len(prior['compiledOutputs']),'inventorySha256':hashlib.sha256(json.dumps(prior['compiledOutputs'],sort_keys=True).encode()).hexdigest()})
            return True
        return False
    def notices(self,tools):
        license=next((p for p in [self.upstream/'LICENSE',self.upstream/'LICENSE.txt'] if p.is_file()),None)
        if license:shutil.copyfile(license,self.out/'licenses'/f'{self.name}.txt')
        for tool in tools:
            for p in (BT/tool/'dist/licenses').rglob('*'):
                if p.is_file():
                    dest=self.out/'licenses'/(tool+'__'+str(p.relative_to(BT/tool/'dist/licenses')).replace('/','__'));shutil.copyfile(p,dest)
        for p in (BT/'llvm/licenses/sdk').rglob('*'):
            if p.is_file() and p.name!='receipts.json':shutil.copyfile(p,self.out/'licenses'/('wasi-sdk__'+str(p.relative_to(BT/'llvm/licenses/sdk')).replace('/','__')))
        if 'jvm' in tools:
            archive=BT/'jvm/.cache/jdk.tar.gz'
            lock=json.loads((BT/'jvm/toolchain.lock.json').read_text())
            if not archive.is_file() or digest(archive)!=lock['jdk']['sha256']:raise RuntimeError('missing pinned JDK compilation license archive')
            with tarfile.open(archive) as t:
                for member in t.getmembers():
                    if '/legal/' in member.name and member.isfile():
                        (self.out/'licenses'/('jdk-compile__'+member.name.split('/legal/',1)[1].replace('/','__'))).write_bytes(t.extractfile(member).read())
        binding_receipts=[]
        modules=Path(self.env['WISP_ROOT'])/'.tools/library-js/node_modules/@bytecodealliance'
        for name in ['jco','jco-transpile','jco-std','preview2-shim']:
            directory=modules/name
            if (directory/'LICENSE').is_file():
                notice=self.out/'licenses'/('bindings__'+name+'__LICENSE')
                shutil.copyfile(directory/'LICENSE',notice)
                package=json.loads((directory/'package.json').read_text())
                binding_receipts.append({'name':name,'version':package['version'],'licenseSha256':digest(notice)})
        host_notice=Path(self.env['WISP_ROOT'])/'LICENSE.txt'
        if host_notice.is_file():shutil.copyfile(host_notice,self.out/'licenses/Wisp-LICENSE.txt')
        write_json(self.out/'binding-license-provenance.json',binding_receipts)
        adapter=BT/'wasm-tools/dist/licenses/Wasmtime-LICENSE'
        if adapter.is_file():shutil.copyfile(adapter,self.out/'licenses/Wasmtime-LICENSE')
    def receipt(self,**values):
        data={'schemaVersion':1,'source':self.source,'applicationSourcesCompiledInWasmtime':False,'sourceCompilationStatus':'pending','nativeApplicationCompilation':False,'bootstrap':'Existing compiler distributions only; no compiler bootstrap was run by this recipe.',**values}
        if self.previousReceipt and ((self.out/'classes').exists() or (self.out/'component.wasm').exists()):
            if self.previousReceipt.get('inputs')!=data.get('inputs') or self.previousReceipt.get('source')!=self.source:raise RuntimeError('existing outputs have different source inputs; choose a fresh --out path')
            for item in self.previousReceipt.get('compiledOutputs',[]):
                path=self.out/item['path']
                if not path.is_file() or digest(path)!=item['sha256']:raise RuntimeError('compiled output checksum changed: '+item['path'])
            component=self.previousReceipt.get('componentOutput')
            if component and digest(self.out/component['path'])!=component['sha256']:raise RuntimeError('Component checksum changed')
        data['witSha256']=digest(HERE/'package.wit')
        if self.previousReceipt and (self.out/'component.wasm').is_file() and self.previousReceipt.get('witSha256',data['witSha256'])!=data['witSha256']:raise RuntimeError('existing Component uses different WIT; choose a fresh --out path')
        data['compilerDistributions']={n:{'manifestSha256':digest(BT/n/'dist/manifest.json'),'lock':json.loads((BT/n/'toolchain.lock.json').read_text())} for n in (['grain'] if self.name=='grain-toml' else ['java' if self.name=='jsoup' else 'kotlin','jvm','teavm'])}
        data['runnerSources']={str(p.relative_to(BT)):digest(p) for p in ([BT/'grain/compile.py',BT/'grain/component.py'] if self.name=='grain-toml' else [BT/'jvm/runner.py',BT/'jvm/runtime.py',BT/'teavm/compile.py',BT/'teavm/c_backend.py',BT/('java' if self.name=='jsoup' else 'kotlin')/'compile.py'])}
        data['wasmtime']={'path':self.env['WISP_WASMTIME'],'sha256':digest(Path(self.env['WISP_WASMTIME']))}
        write_json(self.out/'compiler-receipt.json',data)
    def compiled(self):
        path=self.out/'compiler-receipt.json';data=json.loads(path.read_text())
        data['applicationSourcesCompiledInWasmtime']=True; data['sourceCompilationStatus']='passed'
        outputs=sorted((self.out/'classes').rglob('*.class')) if (self.out/'classes').is_dir() else [self.out/'component.wasm']
        data['compiledOutputs']=[artifact(self.out,p) for p in outputs]
        write_json(path,data)
    def pack(self):
        component=self.out/'component.wasm'
        from notice_bundles import bundle,verify
        notices=bundle(self.out)
        (self.out/'wisp.toml').write_text(f'[package]\nname = "wisp:{self.name}"\nversion = "'+('0.1.0' if self.name=='grain-toml' else self.source['version'])+'"\n\n[component]\npath = "component.wasm"\nsha256 = "'+digest(component)+'"\n\n[metadata]\nlicense = "'+('Apache-2.0' if self.name=='kotlinx-collections-immutable' else 'MIT')+'"\nrepository = '+json.dumps(self.source['repository'])+'\nnotice-files = '+json.dumps(notices)+'\n')
        adapter=HERE/'jco-exnref.mjs'
        self.env['NODE_OPTIONS']=(self.env.get('NODE_OPTIONS','')+' --import '+str(adapter)).strip()
        self.report['packagingAdapter']={'path':str(adapter),'sha256':digest(adapter),'jcoFlag':'--bindgen-enable-wasm-exnref','scope':'JCO transpile argv only, identical for pack and library admission'}
        shutil.copyfile(adapter,self.out/adapter.name)
        wisp=self.env['WISP_CLI']; self.report['packagingTool']={'path':wisp,'sha256':digest(Path(wisp))}
        if (self.out/'library').exists():shutil.rmtree(self.out/'library')
        self.run('wisp-pack',[wisp,'library','pack',self.out,'--out',self.out/'library'],heavy=True)
        self.run('wisp-validate',[wisp,'library','validate',self.out/'library'],heavy=True)
        node_output,_=self.run('node-api-tests',[self.env['WISP_NODE'],HERE/'smoke.mjs',self.out/'library/node/index.js'])
        self.test('generated Node API accepts caller-supplied data and repeated calls',True,json.loads(node_output.strip().splitlines()[-1]))
        observations={name:verify(self.out,self.out/'library'/name) for name in ['node.tgz','rust.crate']}
        self.test('validated npm/Rust artifacts and all archive notices',True,observations)
    def finish(self,error=None):
        if error:self.report['blockers'].append(str(error));print(str(error),file=sys.stderr)
        receipt=self.out/'compiler-receipt.json'
        if receipt.is_file():
            data=json.loads(receipt.read_text())
            if (self.out/'component.wasm').is_file():data['componentOutput']=artifact(self.out,self.out/'component.wasm')
            if error and data.get('sourceCompilationStatus')=='pending':data['sourceCompilationStatus']='failed'
            write_json(receipt,data)
        (self.out/'native-guard.log').write_text(self.guard.read_text() if self.guard.exists() else '')
        if self.guard.exists() and self.guard.stat().st_size:self.report['blockers'].append('native guard triggered: '+self.guard.read_text());self.report['status']='blocked'
        self.report['tests'].append({'name':'native compiler guards remained silent','passed':not (self.guard.exists() and self.guard.stat().st_size)})
        self.report['artifacts']=[artifact(self.out,p) for p in sorted(self.out.rglob('*')) if p.is_file() and p.name!='report.json' and 'native-guards' not in p.parts]
        self.save();print(self.name+': '+self.report['status']);return 0 if self.report['status']=='passed' else 1
