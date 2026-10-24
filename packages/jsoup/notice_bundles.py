"""Retain exact upstream notice bytes within Wisp's 16-file metadata limit."""
from pathlib import Path
import hashlib,json,tarfile

def bundle(out: Path):
    target=out/'notices';target.mkdir(exist_ok=True)
    blobs=[];parts=[];entries=[];size=0
    for p in sorted((out/'licenses').iterdir()):
        if not p.is_file():continue
        data=p.read_bytes();sha=hashlib.sha256(data).hexdigest()
        header=('\n===== '+p.name+'; SHA-256 '+sha+' =====\n').encode()
        if size and size+len(header)+len(data)+1>192*1024:
            blobs.append(b''.join(parts));parts=[];size=0
        name=f'notices-{len(blobs)+1:02}.txt'
        entries.append({'source':str(p.relative_to(out)),'bundle':'notices/'+name,'offset':size+len(header),'bytes':len(data),'sha256':sha})
        parts.extend([header,data,b'\n']);size+=len(header)+len(data)+1
    if parts:blobs.append(b''.join(parts))
    paths=[]
    for i,data in enumerate(blobs):
        p=target/f'notices-{i+1:02}.txt';p.write_bytes(data);paths.append(str(p.relative_to(out)))
    (out/'notice-index.json').write_text(json.dumps({'schemaVersion':1,'entries':entries},indent=2)+'\n')
    if len(paths)>16 or sum(map(len,blobs))>1024**2:raise ValueError('bundled notice metadata exceeds Wisp limits')
    return paths

def verify(out: Path, archive: Path):
    index=json.loads((out/'notice-index.json').read_text())['entries']
    with tarfile.open(archive) as t:
        contents={}
        for item in index:
            name=Path(item['bundle']).name
            if name not in contents:
                matches=[m for m in t.getmembers() if m.name.endswith('/notices/'+name)]
                if len(matches)!=1:raise ValueError('archive notice bundle missing: '+name)
                contents[name]=t.extractfile(matches[0]).read()
                if contents[name]!=(out/item['bundle']).read_bytes():raise ValueError('archive changed notice bundle: '+name)
            actual=contents[name][item['offset']:item['offset']+item['bytes']]
            if actual!=(out/item['source']).read_bytes() or hashlib.sha256(actual).hexdigest()!=item['sha256']:raise ValueError('upstream notice bytes changed: '+item['source'])
    return {'originalNotices':len(index),'bundles':len(contents)}
