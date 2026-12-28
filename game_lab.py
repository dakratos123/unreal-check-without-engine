"""Manage local UE projects, generate reflection tests and exercise a localhost session."""
from pathlib import Path
from datetime import datetime
import json
import os
import re
import subprocess
import sys
import time
import tempfile

import recovery
import unreal_check as uc
import ue_review as review


def editor(engine):
    exe=Path(engine)/'Engine/Binaries'/('Win64/UnrealEditor.exe' if sys.platform=='win32' else 'Linux/UnrealEditor')
    if not exe.is_file():
        raise ValueError(f'Cannot find {exe}')
    return str(exe.resolve())


def descriptor(project):
    project=Path(project).resolve(strict=True)
    games=[project] if project.is_file() else list(project.glob('*.uproject'))
    if len(games)!=1 or games[0].suffix.lower()!='.uproject' or games[0].is_symlink():
        raise ValueError('Select one local .uproject file')
    return games[0]


def favorites(change=None):
    path=Path.home()/'.unreal-check'/'favorites.json'
    entries=set(json.loads(path.read_text(encoding='utf8'))) if path.exists() else set()
    if change:
        entries.symmetric_difference_update([str(descriptor(change))])
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(sorted(entries)),encoding='utf8')
    return entries


def overview(game):
    project=descriptor(game)
    root=project.parent
    data=json.loads(project.read_text(encoding='utf-8-sig'))
    folder=review.state_dir(root)
    history=folder/'history.json'
    runs=folder/'builds/history.jsonl'
    builds=[json.loads(line) for line in runs.read_text(encoding='utf8').splitlines()] if runs.exists() else []
    scans=json.loads(history.read_text(encoding='utf8')) if history.exists() else []
    head=root/'.git/HEAD'
    git=head.read_text(encoding='utf8').strip().removeprefix('ref: refs/heads/') if head.is_file() and not head.is_symlink() else None
    size=sum(p.stat().st_size for p in root.rglob('*') if p.is_file() and not p.is_symlink() and '.git' not in p.parts)
    return dict(project=str(project),version=data.get('EngineAssociation','unknown'),diskMiB=round(size/1048576,1),
                favorite=str(project) in favorites(),localGitBranchOrCommit=git,
                checks=[{k:x['report'][k] for k in ('errors','warnings','files')} for x in scans],
                builds=[{'time':x['time'],'exit':x['exit']} for x in builds[-10:]],snapshots=len(recovery.timeline(root)))


def discover(folder):
    folder=Path(folder).resolve(strict=True)
    result=[]
    for f in uc.walk(folder):
        if f.suffix=='.uproject' and not f.is_symlink():
            try:
                result.append(overview(f))
            except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
                result.append(dict(project=str(f),error=str(exc)))
    return sorted(result,key=lambda r:(not r.get('favorite'),r['project']))


def generate(project,dest):
    """Emit real reflection smoke tests plus separate scenarios for manual review."""
    p=uc.Project(project)
    sources=['#include "Misc/AutomationTest.h"','#include "UObject/Class.h"',
             '#include "UObject/UObjectGlobals.h"','','#if WITH_DEV_AUTOMATION_TESTS']
    scenarios=[]
    for path,t in p.files.items():
        if path.suffix!='.h':
            continue
        module=next(p.owner[path].glob('*.Build.cs')).name[:-9]
        if not re.fullmatch(r'[A-Za-z_]\w*',module):
            continue
        for c in uc.REFLECTED.finditer(t):
            cls=c[3]
            if c[1]!='UCLASS' or not re.fullmatch(r'[AU][A-Za-z_]\w*',cls):
                continue
            body=uc.block(t,c.end()-1)
            ident='FUnrealCheck_'+module+'_'+cls
            sources+=[
                f'IMPLEMENT_SIMPLE_AUTOMATION_TEST({ident}, "UnrealCheck.{module}.{cls}",',
                '    EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)',
                f'bool {ident}::RunTest(const FString& Parameters)','{',
                f'    UClass* Subject = LoadObject<UClass>(nullptr, TEXT("/Script/{module}.{cls[1:]}"));',
                '    if (!TestNotNull(TEXT("Class is registered"), Subject)) return false;']
            cases=[]
            for fn in uc.FUNCTION.finditer(body):
                name=fn[4]
                if not re.fullmatch('[a-zA-Z_]\\w*',name):
                    continue
                sources+=[f'    UFunction* Fn_{name} = Subject->FindFunctionByName(FName(TEXT("{name}")));',
                          f'    TestNotNull(TEXT("{name} is reflected"), Fn_{name});']
                for rpc in ('Server','Client','NetMulticast'):
                    if re.search(r'\b'+rpc+r'\b',fn[1]):
                        flag={'Server':'NetServer','Client':'NetClient','NetMulticast':'NetMulticast'}[rpc]
                        sources.append(f'    TestTrue(TEXT("{name} {rpc}"), Fn_{name} && Fn_{name}->HasAnyFunctionFlags(FUNC_{flag}));')
                        cases.append(f'Call {name} with valid and invalid ownership and check which peers receive state.')
                if re.search('Add|Remove|Take|Drop|Pickup|Equip',name,re.I):
                    cases.append(f'Exercise {name} with valid, duplicate, missing and out-of-capacity inputs.')
            sources+=['    return true;','}','']
            if 'Inventory' in cls:
                cases+=['Fill all slots and attempt one more pickup.','Compare items after death and reconnect.']
            scenarios.append(dict(className=cls,module=module,review=cases or ['Define an expected behavior and a boundary case.']))
    if not scenarios:
        raise ValueError('No supported reflected classes found')
    dest=Path(dest)
    dest.mkdir(parents=True,exist_ok=False)
    (dest/'UnrealCheckTests.cpp').write_text('\n'.join(sources+['#endif','']),encoding='utf8')
    (dest/'scenarios.json').write_text(json.dumps(scenarios,indent=2),encoding='utf8')
    return {'classes':len(scenarios),'folder':str(dest),'status':'Review before copying into an editor test module'}


def commands(game,engine,map_name,clients=2,lag=0,loss=0,port=7777):
    if not re.fullmatch(r'/Game/[A-Za-z0-9_]+(?:/[A-Za-z0-9_]+)*',map_name):
        raise ValueError('Expected /Game/Maps/Level')
    if not (1<=clients<=4 and 0<=lag<=2000 and 0<=loss<=100 and 1024<=port<=65535):
        raise ValueError('Use 1–4 clients, 0–2000 ms, 0–100 percent loss and port 1024–65535')
    base=[editor(engine),str(descriptor(game))]
    options=['-unattended','-nosound','-NoSplash','-NoSteam','-NoLiveCoding']
    server=base+[map_name,'-server','-NullRHI','-MULTIHOME=127.0.0.1',f'-port={port}']+options
    client=base+[f'127.0.0.1:{port}','-game','-windowed','-ResX=800','-ResY=450',
                 f'-PktLag={lag}',f'-PktLoss={loss}']+options
    return {'server':server,**{f'client{i+1}':client.copy() for i in range(clients)}}


def compare_logs(logs):
    """The game emits UE_CHECK phase.key=value on each expected peer."""
    states={}
    errors={}
    for peer,path in logs.items():
        states[peer]={}
        errors[peer]=[]
        with Path(path).open(encoding='utf-8',errors='replace') as stream:
            for line in stream:
                m=re.search(r'\bUE_CHECK\s+([\w.-]+)=(.+)',line)
                if m:
                    states[peer][m[1]]=m[2].strip()
                if re.search('Fatal error|: Error:|NetworkFailure|Assertion failed',line,re.I):
                    errors[peer].append(line.strip()[:500])
    keys=sorted({key for row in states.values() for key in row})
    mismatches={}
    for key in keys:
        values={peer:row.get(key) for peer,row in states.items()}
        if len(set(values.values()))>1:
            mismatches[key]=values
    status='no comparable markers' if not keys or len(states)<2 else 'differences' if mismatches else 'matched markers'
    return dict(status=status,markers=keys,mismatches=mismatches,errors=errors)


def run_session(game,cmds,duration=60,reconnect=False,startup=12):
    if not 5<=duration<=1800 or not 0<=startup<=300:
        raise ValueError('Choose a session of 5–1800 seconds and startup delay of 0–300 seconds')
    root=descriptor(game).parent
    folder=review.state_dir(root)/'sessions'
    folder.mkdir(parents=True,exist_ok=True)
    dest=Path(tempfile.mkdtemp(dir=folder,prefix='session-'))
    processes={}
    logs={}
    early={}
    def launch(peer):
        logs[peer]=dest/(peer+'.log')
        processes[peer]=subprocess.Popen(cmds[peer]+['-abslog='+str(logs[peer])],cwd=root,
                                         stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
    def stop(p):
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
    try:
        launch('server')
        time.sleep(startup)
        if processes['server'].poll() is not None:
            raise RuntimeError(f'Server exited during startup. Inspect {dest}')
        for peer in cmds:
            if peer!='server':
                launch(peer)
        if reconnect:
            time.sleep(duration//2)
            stop(processes['client1'])
            if logs['client1'].exists():
                logs['client1'].rename(dest/'before-reconnect.log')
            launch('client1')
        time.sleep(duration-duration//2 if reconnect else duration)
        early={peer:p.poll() for peer,p in processes.items() if p.poll() is not None}
    finally:
        for proc in reversed(list(processes.values())):
            stop(proc)
    missing=[k for k,p in logs.items() if not p.exists()]
    report=compare_logs({k:p for k,p in logs.items() if p.exists()})
    report.update(folder=str(dest),earlyExits=early,missingLogs=missing)
    if missing or early or any(report['errors'].values()):
        report['status']='incomplete or runtime errors'
    (dest/'report.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    return report


def automation_commands(game,engine):
    project=descriptor(game)
    reports=review.state_dir(project.parent)/'automation'/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    return [editor(engine),str(project),'-unattended','-nop4','-NullRHI','-nosound',
            '-ExecCmds=Automation RunTests UnrealCheck','-TestExit=Automation Test Queue Empty',
            '-ReportExportPath='+str(reports)]


def automation(cmd,game):
    reports=Path(cmd[-1].split('=',1)[1])
    reports.mkdir(parents=True,exist_ok=False)
    with (reports/'process.log').open('wb') as out:
        proc=subprocess.run(cmd,cwd=descriptor(game).parent,stdout=out,stderr=subprocess.STDOUT,timeout=900)
    index=reports/'index.json'
    result=dict(exitCode=proc.returncode,folder=str(reports),status='No confirmed tests')
    if index.exists():
        data=json.loads(index.read_text(encoding='utf-8-sig'))
        tests=data.get('tests',[])
        result['cases']=[(t.get('fullTestPath'),t.get('state')) for t in tests]
        if tests:
            result['status']='passed' if not proc.returncode and all(t.get('state') in ('Success','SuccessWithWarnings') for t in tests) else 'review failures or skipped tests'
    return result


def github_status(repo):
    """Only for a public repository explicitly entered by the operator."""
    import urllib.request
    if not re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9_][A-Za-z0-9_.-]*',repo):
        raise ValueError('Enter owner/repository')
    url='https://api.github.com/repos/'+repo
    def fetch(suffix):
        with urllib.request.urlopen(url+suffix,timeout=12) as response:
            return json.loads(response.read(4*1024*1024))
    info=fetch('')
    runs=fetch('/actions/runs?per_page=5')
    return {'project':info['html_url'],'defaultBranch':info['default_branch'],'openIssuesAndPRs':info['open_issues_count'],
            'recentRuns':[{k:item[k] for k in ('name','head_branch','status','conclusion','html_url')}
                          for item in runs['workflow_runs']]}
