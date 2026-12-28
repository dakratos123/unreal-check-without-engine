"""Explicit UE builds for trusted projects. Discovery never runs an executable."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from datetime import datetime

import log_summary
from ue_review import state_dir


def installations():
    paths=[]
    if os.getenv('UE_ROOT'):
        paths.append(Path(os.environ['UE_ROOT']))
    if sys.platform=='win32':
        paths.extend((Path(os.getenv('ProgramFiles',r'C:\Program Files'))/'Epic Games').glob('UE_5.*'))
        db=Path(os.getenv('PROGRAMDATA',r'C:\ProgramData'))/'Epic/UnrealEngineLauncher/LauncherInstalled.dat'
        if db.is_file():
            try:
                for item in json.loads(db.read_text(encoding='utf-8-sig'))['InstallationList']:
                    if item.get('AppName','').startswith('UE_5.'):
                        paths.append(Path(item['InstallLocation']))
            except (OSError,ValueError,TypeError,KeyError,AttributeError):
                pass
    else:
        for folder in (Path('/opt'),Path.home()):
            paths.extend(folder.glob('UE_5.*'))
            paths.append(folder/'UnrealEngine')
    return sorted({x.resolve() for x in paths if script(x).is_file()})


def script(engine):
    return Path(engine)/'Engine/Build/BatchFiles'/('Build.bat' if sys.platform=='win32' else 'Linux/Build.sh')


def command(project,engine,target=None):
    if not (sys.platform=='win32' or sys.platform.startswith('linux')):
        raise ValueError('Build integration currently supports Windows and Linux')
    project=Path(project).resolve()
    if project.is_dir():
        matches=list(project.glob('*.uproject'))
        if len(matches)!=1:
            raise ValueError('Choose a single .uproject file')
        project=matches[0]
    if project.suffix.lower()!='.uproject' or not project.is_file():
        raise ValueError('Missing .uproject')
    target=target or project.stem+'Editor'
    if not re.fullmatch(r'[A-Za-z_]\w*',target):
        raise ValueError('Invalid target name')
    path=script(engine).resolve()
    if not path.is_file():
        raise ValueError(f'No build script at {path}')
    if sys.platform=='win32' and re.search(r'[&|<>^%!"]',str(project)+str(path)):
        raise ValueError('Unsupported batch path characters')
    return [str(path),target,'Win64' if sys.platform=='win32' else 'Linux','Development',
            '-Project='+str(project),'-WaitMutex','-NoHotReloadFromIDE']


TIPS={'LNK2019':'Check the missing definition and Build.cs dependencies.',
      'LNK2005':'Check duplicate definitions across translation units.',
      'C1083':'Check include paths and module visibility.',
      'C2039':'Check the member name and engine version.',
      'C2065':'Check declaration order and spelling.',
      'C2664':'Compare argument types against the declared signature.',
      'MSB3073':'This wrapper reports a failed command. Look earlier for the first compiler error.'}


def build(project,engine,target=None):
    cmd=command(project,engine,target)
    root=Path(cmd[4].split('=',1)[1]).parent
    import recovery
    key=recovery.snapshot(root,'UE build input')
    folder=state_dir(root)/'builds'
    folder.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder,prefix='build-',suffix='.log',delete=False) as log:
        proc=subprocess.run(cmd,cwd=root,stdout=log,stderr=subprocess.STDOUT,
                            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    path=Path(log.name)
    errors=[]
    with path.open(encoding='utf-8',errors='replace') as stream:
        for line in stream:
            if log_summary.BAD.search(line) or 'undefined reference' in line:
                errors.append(line.strip()[:500])
                if len(errors)>=10:
                    break
    record={'time':datetime.now().isoformat(timespec='seconds'),'exit':proc.returncode,
            'target':cmd[1],'log':str(path),'first':errors[0] if errors else '',
            'hint':next((v for k,v in TIPS.items() if errors and k in errors[0]),'Check the full build log.'),
            'later':errors[1:]}
    record['snapshot']=key
    record['restorableSuccess']=proc.returncode==0 and recovery.mark_success(root,key)
    with (folder/'history.jsonl').open('a',encoding='utf8') as out:
        out.write(json.dumps(record)+'\n')
    return record
