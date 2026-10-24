#!/usr/bin/env python3
"""Compare real compiler requests on Wasmtime and the unchanged upstream Node API."""
import argparse
import base64
import copy
import json
from pathlib import Path
from wasmtime_host import compileEngine,runRequest


def require(condition,context):
    if not condition:
        raise RuntimeError(str(context))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--module',type=Path,required=True)
    p.add_argument('--node-observations',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    cases=json.loads((Path(__file__).parent/'runtime-cases.json').read_text())
    cases={x['name']:x for x in cases}
    node=json.loads(a.node_observations.read_text())
    require(node['errorCount']==0 and node['requestCount']==node['passedRequestCount']==47,node)
    report=dict(schemaVersion=1,observations=[],summary=dict(passed=False,matchedNodeRequests=0,binaryEncodingRequests=0))
    with compileEngine(a.module) as engine:
        for observed in node['observations']:
            name=observed['caseName'];request=copy.deepcopy(cases[name]['request']);before=copy.deepcopy(request)
            result=runRequest(engine,request)
            result['diagnostics']=result['diagnostics'] or []
            result['emittedFiles']={k:v for k,v in result['files'].items() if k not in request['files'] or request['files'][k]!=v}
            require(request==before,'caller files mutated')
            require(result==observed['result'],dict(case=name,expected=observed['result'],actual=result))
            report['observations'].append(dict(caseName=name,requestNumber=observed['requestNumber'],passed=True,result=result))
            report['summary']['matchedNodeRequests']+=1
            a.out.write_text(json.dumps(report,indent=2,ensure_ascii=True)+'\n')
        # Unlike the upstream text-map API, this host can supply byte files.
        text="export const marker: number = 'wrong';\n"
        for encoding,bom in [('utf-16le',b'\xff\xfe'),('utf-8',b'\xef\xbb\xbf')]:
            raw=bom+text.encode(encoding)
            request=dict(cwd='/p',args=['--strict','--noEmit','--types','','--lib','es2022','a.ts'],files={'/p/a.ts':{'base64':base64.b64encode(raw).decode()}},diagnostics='json')
            result=runRequest(engine,request)
            require(result['exitCode']==2 and [d['code'] for d in result['diagnostics']]==[2322],result)
            diagnostic=result['diagnostics'][0]
            require(diagnostic['pos']==13 and diagnostic['end']==19,diagnostic)
            require(result['stderr']=='' and result['stdout']=='',result)
            report['observations'].append(dict(caseName=encoding+'-bom-source',passed=True,result=result))
            report['summary']['binaryEncodingRequests']+=1
    report['summary']['passed']=True
    report['summary']['requestCount']=len(report['observations'])
    a.out.write_text(json.dumps(report,indent=2,ensure_ascii=True)+'\n')
    print(json.dumps(report['summary']))

if __name__=='__main__':main()
