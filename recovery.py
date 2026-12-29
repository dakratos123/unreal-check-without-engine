"""Content-addressed, project-local source history. No reset, checkout or deletion."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid

import ue_review as review
import unreal_check as uc


def paths(root):
    for f in uc.walk(root):
        if (f.suffix in uc.SOURCES+('.cs','.uproject','.uplugin','.ini','.usf','.ush')
                and f.is_file() and not f.is_symlink() and f.resolve()==f):
            yield f


def digest(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(root,label='manual'):
    root=Path(root).resolve()
    entries={}
    store=review.state_dir(root)/'history'
    store.mkdir(parents=True,exist_ok=True)
    for f in paths(root):
        data=f.read_bytes()
        key=digest(data)
        entries[f.relative_to(root).as_posix()]=key
        dest=store/key
        if not dest.exists():
            with tempfile.NamedTemporaryFile(dir=store,delete=False) as tmp:
                tmp.write(data)
            os.replace(tmp.name,dest)
    if not entries:
        raise ValueError('No source or configuration files found')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'-'+uuid.uuid4().hex[:6]
    record=dict(id=stamp,label=label,files=entries)
    with (store/(stamp+'.json')).open('x',encoding='utf8') as out:
        json.dump(record,out)
    return stamp


def record(root,key):
    if key=='green':
        key=(review.state_dir(root)/'last-green').read_text().strip()
    if not re.fullmatch(r'\d{8}T\d{12}-[a-f0-9]{6}',key):
        raise ValueError('Invalid snapshot ID')
    return json.loads((review.state_dir(root)/'history'/(key+'.json')).read_text(encoding='utf8'))


def timeline(root):
    folder=review.state_dir(root)
    green=(folder/'last-green').read_text().strip() if (folder/'last-green').exists() else None
    result=[]
    for f in sorted((folder/'history').glob('*.json'),reverse=True):
        item=record(root,f.stem)
        result.append(dict(id=f.stem,label=item['label'],files=len(item['files']),green=f.stem==green))
    return result


def compare(root,a,b=None):
    old=record(root,a)['files']
    current=record(root,b)['files'] if b else {f.relative_to(root).as_posix():digest(f.read_bytes()) for f in paths(root)}
    return {f:('added' if f not in old else 'missing' if f not in current else 'modified')
            for f in sorted(old.keys()|current.keys()) if old.get(f)!=current.get(f)}


def mark_success(root,key):
    if compare(root,key):
        return False
    (review.state_dir(root)/'last-green').write_text(key)
    return True


def plan(root,key,only=None):
    files=record(root,key)['files']
    if only and only not in files:
        raise ValueError('File absent from this snapshot')
    rows=[]
    for name in ([only] if only else files):
        target=review.source(root,name)
        if target.is_symlink() or target.exists() and not target.is_file():
            raise ValueError('Expected regular file')
        sha=files[name]
        if not re.fullmatch('[a-f0-9]{64}',sha):
            raise ValueError('Invalid snapshot metadata')
        data=(review.state_dir(root)/'history'/sha).read_bytes()
        if digest(data)!=sha:
            raise ValueError('Damaged snapshot')
        current=target.read_bytes() if target.exists() else None
        if current!=data:
            rows.append((name,current,data))
    return rows


def restore(root,rows):
    """Restore only changed or missing paths, keeping any new user files."""
    if not rows:
        raise ValueError('No changes to restore')
    prior=snapshot(root,'before restore') if any(paths(root)) else None
    created=[]
    try:
        for name,old,new in rows:
            if old is None:
                target=review.source(root,name)
                target.parent.mkdir(parents=True,exist_ok=True)
                with target.open('xb') as out:
                    out.write(new)
                created.append((target,new))
        edits=[item for item in rows if item[1] is not None]
        if edits:
            review.apply(root,edits)
    except Exception:
        for f,data in created:
            if f.read_bytes()==data:
                f.unlink()
        raise
    return prior


def git_checkpoint(root):
    """Use a separate Git index, excluding staged changes outside the source set."""
    root=Path(root).resolve()
    with tempfile.TemporaryDirectory() as work:
        env=dict(os.environ,GIT_INDEX_FILE=str(Path(work)/'index'))
        def git(*args,data=None):
            proc=subprocess.run(['git','-C',str(root),*args],env=env,input=data,capture_output=True)
            if proc.returncode:
                raise ValueError(proc.stderr.decode(errors='replace'))
            return proc.stdout.decode().strip()
        if Path(git('rev-parse','--show-toplevel')).resolve()!=root:
            raise ValueError('Select the game repository root')
        head=git('rev-parse','HEAD')
        git('read-tree',head)
        patterns=['*'+ext for ext in uc.SOURCES+('.cs','.uproject','.uplugin','.ini','.usf','.ush')]
        patterns+=[':(exclude,glob)**/'+s+'/**' for s in sorted(uc.SKIP)]
        git('add','-A','--',*[p for p in patterns if p.startswith(':') or git('ls-files','--cached','--others','--exclude-standard','--',p)])
        tree=git('write-tree')
        commit=git('commit-tree',tree,'-p',head,'-m','Unreal Check source checkpoint')
        ref='refs/unreal-check/'+uuid.uuid4().hex
        git('update-ref',ref,commit)
        return ref


def cleanup_preview(root):
    root=Path(root).resolve()
    result={}
    for rel in ('Intermediate/Build','Intermediate/ProjectFiles','Saved/Logs'):
        f=root/rel
        if f.is_dir() and f.resolve()==f:
            # Never move a source tree, repository or linked subtree with generated files.
            total=0
            safe=True
            def failed(exc):
                raise exc
            for parent,dirs,names in os.walk(f,onerror=failed):
                for name in dirs+names:
                    x=Path(parent)/name
                    if name=='.git' or x.is_symlink() or x.resolve()!=x or x.suffix in ('.uproject','.uplugin','.uasset','.umap'):
                        safe=False
                        break
                    if x.is_file():
                        total+=x.stat().st_size
                if not safe:
                    break
            if safe:
                result[rel]=total
    return result


def quarantine(root,selected):
    root=Path(root).resolve()
    if not any(root.glob('*.uproject')) and not any(root.glob('*.uplugin')):
        raise ValueError('Cleanup requires a .uproject or .uplugin at the selected root')
    allowed=cleanup_preview(root)
    if not selected or not set(selected)<=allowed.keys():
        raise ValueError('Choose an available generated directory')
    folder=review.state_dir(root)/'quarantine'/uuid.uuid4().hex
    folder.mkdir(parents=True)
    moved=[]
    try:
        for rel in sorted(set(selected)):
            dest=folder/rel
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.move(root/rel,dest)      # the game may be on another drive
            moved.append(rel)
    except Exception:
        for rel in reversed(moved):
            shutil.move(folder/rel,root/rel)
        raise
    return folder
