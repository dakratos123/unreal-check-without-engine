"""Bounded in-process preprocessing and explicit, data-only rule packs."""
import concurrent.futures
import fnmatch
from functools import lru_cache
import json
import os
from pathlib import Path
import re


@lru_cache(maxsize=256)
def cached(text,strip):
    return strip(text)


def read_sources(paths,strip,workers,max_mb,cache):
    if not 0<=workers<=32 or max_mb<0:
        raise ValueError('Workers must be 0 to 32 and source limit must be non-negative')
    if max_mb and sum(p.stat().st_size for p in paths)>max_mb*1024**2:
        raise ValueError('Source budget exceeded. Select a smaller module or raise --max-source-mb.')
    def read(path):
        text=path.read_text(encoding='utf-8-sig',errors='replace')
        return cached(text,strip) if cache and len(text)<=32768 else strip(text)
    count=workers or min(8,os.cpu_count() or 1)
    if count==1 or len(paths)<8:
        return {p:read(p) for p in paths}
    with concurrent.futures.ThreadPoolExecutor(max_workers=count) as pool:
        return dict(zip(paths,pool.map(read,paths)))


def custom(project,packs,ignore):
    for path in packs:
        path=Path(path)
        if path.stat().st_size>256*1024:
            raise ValueError('Rule pack too large')
        pack=json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(pack,dict) or not isinstance(pack.get('rules'),list) or len(pack['rules'])>100:
            raise ValueError('Expected rules array with at most 100 rules')
        for rule in pack['rules']:
            if not isinstance(rule,dict) or not all(isinstance(rule.get(k),str) and rule[k] for k in ('id','contains','message')):
                raise ValueError('Each rule needs id, contains, message')
            if not re.fullmatch('[A-Z0-9-]{1,48}',rule['id']) or not isinstance(rule.get('glob','*'),str):
                raise ValueError('Invalid rule identifier or glob')
            for f,t in project.files.items():
                if fnmatch.fnmatchcase(f.relative_to(project.root).as_posix(),rule.get('glob','*')):
                    pos=t.find(rule['contains'])
                    if pos>=0:
                        project.say('warning',f,t,pos,f"[EXT-{rule['id']}] {rule['message']}")
    if ignore:
        project.problems[:]=[(level,file,msg) for level,file,msg in project.problems if
           level!='warning' or not any(msg.startswith(f'[{code}]') for code in ignore)]
