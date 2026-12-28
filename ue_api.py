"""Generate an offline API lookup index from local UE runtime headers."""
from pathlib import Path
import json
import re
import sqlite3

import unreal_check as uc
from analysis_rules import STRINGS

CLASS=re.compile(r'\b(?:class|struct)\s+(?:\w+_API\s+)?([AUFI]\w+)\s*(?:final\s*)?(?::\s*(?:public\s+)?(\w+)[^;{}]*)?\{')
METHOD=re.compile(r'(?m)^[ \t]*(?:virtual\s+|static\s+|inline\s+|FORCEINLINE\s+|\w+_API\s+)*'
                  r'(?:(?:const|unsigned)\s+)?[\w:<>*&]+[ \t*&]+(\w+)\s*\(([^;{}()]*)\)\s*(?:const\s*)?(?:override\s*)?[;{]')
DEPRECATED=re.compile(r'UE_DEPRECATED\s*\(\s*([\d.]+)\s*,\s*"([^"]+)"\s*\)\s*$',re.S)


def create(engine,destination):
    engine=Path(engine).resolve()
    src=engine/'Engine/Source/Runtime'
    if not src.is_dir():
        raise ValueError('Expected Engine/Source/Runtime')
    version=json.loads((engine/'Engine/Build/Build.version').read_text(encoding='utf-8-sig'))
    label=f"{int(version['MajorVersion'])}.{int(version['MinorVersion'])}"
    dest=Path(destination)
    dest.touch(exist_ok=False)
    count=0
    try:
        db=sqlite3.connect(dest)
        try:
            db.executescript('''CREATE TABLE info(version TEXT);
                CREATE TABLE entries(owner TEXT, member TEXT, params TEXT, header TEXT, module TEXT, parent TEXT, obsolete TEXT);''')
            db.execute('INSERT INTO info VALUES (?)',(label,))
            for file in uc.walk(src):
                if file.suffix!='.h' or file.is_symlink() or file.stat().st_size>8*1024**2:
                    continue
                parts=file.relative_to(src).parts
                pos=next((i for i,x in enumerate(parts) if x in ('Public','Classes')),0)
                if not pos:
                    continue
                module=parts[pos-1]
                header='/'.join(parts[pos+1:])
                raw=uc.strip_comments(file.read_text(encoding='utf-8-sig',errors='replace'))
                text=STRINGS.sub(uc.blank,raw)
                for c in CLASS.finditer(text):
                    name,parent=c[1],c[2] or ''
                    body=uc.block(text,c.end()-1)
                    rows=[(name,'','',header,module,parent,'')]
                    depth=cursor=0
                    for fn in METHOD.finditer(body):
                        depth+=body.count('{',cursor,fn.start())-body.count('}',cursor,fn.start())
                        cursor=fn.start()
                        if depth or fn[1] in ('if','for','while','return'):
                            continue
                        start=c.end()+fn.start()
                        dep=DEPRECATED.search(raw[max(0,start-512):start])
                        rows.append((name,fn[1],' '.join(fn[2].split()),header,module,parent,dep[2] if dep else ''))
                    db.executemany('INSERT INTO entries VALUES (?,?,?,?,?,?,?)',rows)
                    count+=len(rows)
            if not count:
                raise ValueError('No supported public headers found')
            db.execute('CREATE INDEX by_owner ON entries(owner,member)')
            db.commit()
        finally:
            db.close()
    except Exception:
        dest.unlink(missing_ok=True)
        raise
    return {'version':label,'rows':count,'file':str(dest)}


def connect(dbfile):
    db=sqlite3.connect(Path(dbfile).resolve().as_uri()+'?mode=ro',uri=True)
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA trusted_schema=OFF')
    return db


def query(db,name,member):
    seen=set()
    rows=[]
    while name and name not in seen and len(seen)<32:
        seen.add(name)
        rows.extend(dict(r) for r in db.execute('SELECT * FROM entries WHERE owner=? AND member=? LIMIT 50',(name,member)))
        if not member:
            break
        parent=db.execute('SELECT parent FROM entries WHERE owner=? AND member="" LIMIT 1',(name,)).fetchone()
        name=parent[0] if parent else ''
    return rows


def lookup(dbfile,symbol):
    owner,_,member=symbol.partition('::')
    db=connect(dbfile)
    try:
        return {'version':db.execute('SELECT version FROM info').fetchone()[0],'matches':query(db,owner,member)}
    finally:
        db.close()


def check(root,dbfile,version):
    project=uc.Project(root)
    db=connect(dbfile)
    try:
        index_version=db.execute('SELECT version FROM info').fetchone()[0]
        if version!='unknown' and '.'.join(version.split('.')[:2])!=index_version:
            raise ValueError(f'API index {index_version} does not match UE {version}')
        cache={}
        def matches(owner,member):
            if (owner,member) not in cache:
                cache[owner,member]=query(db,owner,member)
            return cache[owner,member]
        for file,raw in project.files.items():
            text=STRINGS.sub(uc.blank,raw)
            for call in re.finditer(r'\b([AUF]\w+)::(\w+)\s*\(([^();{}]*)\)\s*(?=[;,)]|$)',text):
                name,member=call[1],call[2]
                if not matches(name,''):
                    continue
                found=matches(name,member)
                if not found:
                    msg=f'{name}::{member} absent from partial UE {index_version} index. Verify spelling and macros.'
                else:
                    n=len(uc.arguments(call[3]))
                    def accepts(x):
                        params=x['params']
                        if '...' in params:
                            return True
                        total=len(uc.arguments(params)) if params!='void' else 0
                        return total-params.count('=')<=n<=total
                    valid=[x for x in found if accepts(x)]
                    if not valid:
                        msg=f"{name}::{member}: check {n} arguments against ({found[0]['params']}) in {found[0]['header']} ({found[0]['module']})."
                    elif all(x['obsolete'] for x in valid):
                        msg=f"{name}::{member}: {valid[0]['obsolete']}"
                    else:
                        continue
                project.say('warning',file,text,call.start(),'[UE-API] '+msg)
        return [dict(level=l,location=w,message=m) for l,w,m in project.problems]
    finally:
        db.close()
