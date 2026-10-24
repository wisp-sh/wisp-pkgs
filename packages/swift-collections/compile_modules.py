#!/usr/bin/env python3
"""Compile real Swift targets separately to stay within the shared RAM budget.

The caller holds compiler-memory.lock for this entire process. This runner must
not reacquire that lock. Every frontend/link stage is a Wasmtime compiler guest.
"""
import argparse
import json
import os
import resource
from pathlib import Path
import subprocess
import sys
import tempfile

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--source',required=True,type=Path)
p.add_argument('--work',required=True,type=Path)
p.add_argument('--wrapper',required=True,type=Path)
p.add_argument('--wit',required=True,type=Path)
p.add_argument('-o',required=True,type=Path)
a=p.parse_args()
tools=Path(os.environ['WISP_BUILDTOOLS_ROOT'])
sys.path.insert(0,str(tools/'swift'))
from runtime import command, integrity, sha, binding, prepared_shards
from compat import self_test
integrity()
base=a.work.resolve();base.mkdir(parents=True,exist_ok=True)
work=Path(tempfile.mkdtemp(prefix='run-',dir=base))
module_report=base/'module-build.json'
modules=work/'modules';modules.mkdir(exist_ok=True)
objects=work/'objects';objects.mkdir(exist_ok=True)
cache=work/'mcache';cache.mkdir(exist_ok=True)
source=a.source.resolve()
mounts=[(work,'/work'),(source,'/source'),(tools/'swift/dist/sysroot','/sysroot')]
streamed = os.environ.get('WISP_SWIFT_HOST_BACKEND') == 'streamed'
compatibility_test = None if streamed else self_test(binding())
record={'workDirectory':str(work),'compatibilityRegression':compatibility_test,'schemaVersion':1,'fullyWasmHostedBuild':True,'modules':[],'commands':[], 'driver':{'path':str(Path(__file__).resolve()),'sha256':sha(Path(__file__).resolve())}, 'runtimeSha256':sha(tools/'swift/runtime.py')}
if streamed:
    # Explicit shard.py preparation happens before native application guards.
    # Verification here only reads and hashes the prepared compiler artifacts.
    shards = prepared_shards('swift-frontend')
    record['compilerShards'] = shards
    images = ['swift-frontend-primary', *['swift-frontend:'+Path(p['path']).stem for p in [shards['state'],*shards['shards']]], 'swift-frontend','wasm-ld-primary','wasm-ld-llvm.so','wasm-ld']
else:
    bootstrap = subprocess.run([sys.executable,str(tools/'swift/multisplit.py')],capture_output=True,text=True)
    record['commands'].append({'stage':'native-compiler-bootstrap-only','exitCode':bootstrap.returncode,'stdout':bootstrap.stdout,'stderr':bootstrap.stderr})
    module_report.write_text(json.dumps(record,indent=2)+'\n')
    if bootstrap.returncode: raise SystemExit('compiler multi-split bootstrap failed: '+bootstrap.stderr)
    images = ['swift-frontend-primary','backend-primary','part0','part1','swift-frontend','wasm-ld-primary','wasm-ld-llvm.so','wasm-ld']
for image_name in images:
    argv=[sys.executable,str(tools/'swift/precompile.py'),image_name]
    print('Warming compiler cache '+image_name,flush=True)
    result=subprocess.run(argv,capture_output=True,text=True)
    record['commands'].append({'stage':'jit-cache','argv':argv,'exitCode':result.returncode,'stdout':result.stdout,'stderr':result.stderr})
    module_report.write_text(json.dumps(record,indent=2)+'\n')
    if result.returncode:
        print(result.stderr,flush=True)
        raise SystemExit('compiler cache warm-up failed: '+image_name+' '+str(result.returncode))
for name in ['InternalCollectionsUtilities','DequeModule','OrderedCollections']:
    sources=sorted((source/'Sources'/name).rglob('*.swift'))
    guests=['/source/'+p.relative_to(source).as_posix() for p in sources]
    common=['-frontend','-parse-as-library',*guests,'-module-name',name,
            '-disable-implicit-concurrency-module-import','-disable-implicit-string-processing-module-import',
            '-target','wasm32-unknown-wasip1','-disable-objc-interop',
            '-sdk','/sysroot/wasi-sysroot','-resource-dir','/sysroot/swift/lib/swift_static',
            '-use-static-resource-dir','-module-cache-path','/work/mcache',
            '-I','/work/modules','-no-color-diagnostics','-empty-abi-descriptor']
    entry={'name':name,'sources':[{'path':str(p),'sha256':sha(p)} for p in sources]}
    for stage,flags,suffix in [('interface',['-emit-module'],'.swiftmodule'),('object',['-c','-whole-module-optimization'],'.o')]:
        guest='/work/'+('modules/' if stage=='interface' else 'objects/')+name+suffix
        argv=command('swift-frontend',[*common,*flags,'-o',guest],mounts)
        print('Building '+name+' '+stage,flush=True)
        result=subprocess.run(list(map(str,argv)))
        record['commands'].append({'module':name,'stage':stage,'argv':list(map(str,argv)),'exitCode':result.returncode,'maxChildRssKiB':resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss})
        module_report.write_text(json.dumps(record,indent=2)+'\n')
        if result.returncode:raise SystemExit('Swift module '+name+' '+stage+' exited '+str(result.returncode))
    entry['artifacts']=[{'path':str(f),'bytes':f.stat().st_size,'sha256':sha(f)} for f in [modules/(name+'.swiftmodule'),objects/(name+'.o')]]
    record['modules'].append(entry)
argv=[sys.executable,str(tools/'swift/compile.py'),str(a.wrapper),'--whole-module','--minimal-imports','--module-search-path',str(modules)]
for f in sorted(objects.glob('*.o')):argv+=['--link-object',str(f)]
argv+=['--component','--wit',str(a.wit),'--world','swift-collections','--timeout','1000','-o',str(a.o)]
print('Building wrapper and linking target objects',flush=True)
result=subprocess.run(argv)
record['commands'].append({'stage':'component','argv':argv,'exitCode':result.returncode,'maxChildRssKiB':resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss})
module_report.write_text(json.dumps(record,indent=2)+'\n')
if result.returncode:raise SystemExit(result.returncode)
