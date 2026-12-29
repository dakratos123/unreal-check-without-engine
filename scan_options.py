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


def read_text(path):
    """UTF-8 or UTF-16 with a byte order mark, as Visual Studio may save it."""
    raw=path.read_bytes()
    encoding='utf-16' if raw[:2] in (b'\xff\xfe',b'\xfe\xff') else 'utf-8-sig'
    return raw.decode(encoding,'replace').replace('\r\n','\n').replace('\r','\n')


def read_sources(paths,strip,workers,max_mb,cache):
    if not 0<=workers<=32 or max_mb<0:
        raise ValueError('Workers must be 0 to 32 and source limit must be non-negative')
    if max_mb and sum(p.stat().st_size for p in paths)>max_mb*1024**2:
        raise ValueError('Source budget exceeded. Select a smaller module or raise --max-source-mb.')
    def read(path):
        text=read_text(path)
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


def limit_memory(mb):
    """CLI-only per-process address space (Linux) or committed bytes (Windows)."""
    import sys
    if not 128<=mb<=1048576:
        raise ValueError('Choose a memory limit between 128 and 1048576 MiB')
    size=mb*1024**2
    if sys.platform.startswith('linux'):
        import resource
        soft,hard=resource.getrlimit(resource.RLIMIT_AS)
        if soft!=resource.RLIM_INFINITY:
            size=min(soft,size)
        resource.setrlimit(resource.RLIMIT_AS,(size,hard))
    elif sys.platform=='win32':
        import ctypes as c
        from ctypes import wintypes as w
        class Limits(c.Structure):
            _fields_=[('times',c.c_longlong*2),('flags',w.DWORD),('min',c.c_size_t),
                      ('max',c.c_size_t),('count',w.DWORD),('affinity',c.c_size_t),
                      ('priority',w.DWORD),('scheduling',w.DWORD)]
        class Extended(c.Structure):
            _fields_=[('basic',Limits),('io',c.c_ulonglong*6),('process',c.c_size_t),
                      ('job',c.c_size_t),('peaks',c.c_size_t*2)]
        kernel=c.WinDLL('kernel32',use_last_error=True)
        kernel.CreateJobObjectW.restype=w.HANDLE
        kernel.GetCurrentProcess.restype=w.HANDLE
        kernel.SetInformationJobObject.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD]
        kernel.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE]
        info=Extended()
        info.basic.flags=0x100
        info.process=size
        job=kernel.CreateJobObjectW(None,None)
        if not job or not kernel.SetInformationJobObject(job,9,c.byref(info),c.sizeof(info)) or not kernel.AssignProcessToJobObject(job,kernel.GetCurrentProcess()):
            raise c.WinError(c.get_last_error())
    else:
        raise ValueError('Memory ceiling supported on Windows and Linux only')
