"""Shared offline review for the desktop, command line and local AI clients."""
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import sys

import asset_checks
import engine_tools
import log_summary
import project_insights as pi
import ue_review as review
import unreal_check as uc

HELP={
'C1083':('Hlavičku nelze otevřít. Zkontroluj cestu a závislosti modulu.','#include "Missing.h"','#include "Folder/Actual.h"'),
'C2065':('Neznámý identifikátor. Zkontroluj deklaraci, překlep a rozsah platnosti.','Count = 1;', 'int32 Count = 1;'),
'C2039':('Typ tento člen nezná. Porovnej název s hlavičkou své verze UE.','Actor->GetActorLocatoin()', 'Actor->GetActorLocation()'),
'C2664':('Argument má jiný typ, než funkce očekává. Ověř její podpis.','SetVisible("yes")','SetVisible(true)'),
'LNK2019':('Chybí definice nebo závislost. Porovnej podpis s implementací a Build.cs.','void Open();','void ADoor::Open() {}'),
'LNK2005':('Symbol je definovaný vícekrát. Ponech jednu definici nebo použij inline.','int Count = 0; // header','extern int Count; // header'),
'MSB3073':('Sestavení skončilo chybou. Hledej předchozí diagnostiku překladače.','',''),
'LNK1120':('Součet nenalezených symbolů. Nejprve řeš konkrétní chyby linkeru.','',''),
'C0000':('Ověř první chybu, oprav ji a spusť kontrolu znovu.','','')}
CODES=re.compile(r'\b(?:C|LNK|MSB|UHT)\d{3,5}\b',re.I)


def resolve(lines):
    groups={}
    for n,line in enumerate(lines,1):
        m=CODES.search(line)
        if not (log_summary.BAD.search(line) or re.search(r'undefined reference|undefined symbol|fatal error:|\berror:',line,re.I)):
            continue
        code=m[0].upper() if m else 'OTHER'
        if code=='OTHER' and re.search(r'undefined reference|undefined symbol',line,re.I):
            code='LNK2019'
        if 'file not found' in line.lower():
            code='C1083'
        text=re.split(r'(?:fatal )?error\s*(?:\w+\d+)?\s*:',line,maxsplit=1,flags=re.I)[-1].strip()
        key=(code,text)
        if key in groups:
            groups[key]['count']+=1
            continue
        cz,bad,good=HELP.get(code,HELP['C0000'])
        follow=code in ('MSB3073','LNK1120') or 'BUILD FAILED' in line
        groups[key]=dict(code=code,firstLine=n,count=1,example=line.strip()[:600],
                         priority=3 if follow else 1 if code=='C1083' else 2,
                         en=engine_tools.TIPS.get(code,'Review this diagnostic and rebuild after the first correction.'),
                         cs=cz,illustration=[bad,good] if bad else [])
    return sorted(groups.values(),key=lambda g:(g['priority'],g['firstLine']))


def doctor(root):
    root=Path(root)
    tools={k:shutil.which(k) for k in ('clang++','dotnet','git','cl','msbuild','g++','cmake')}
    versions={}
    for engine in engine_tools.installations():
        try:
            v=json.loads((engine/'Engine/Build/Build.version').read_text(encoding='utf-8-sig'))
            versions[str(engine)]=f"{int(v['MajorVersion'])}.{int(v['MinorVersion'])}"
        except (OSError,ValueError,TypeError,KeyError):
            versions[str(engine)]='unknown'
    out={'platform':sys.platform,'tools':tools,'engines':versions,
         'targets':[x.relative_to(root).as_posix() for x in uc.walk(root) if x.name.endswith('.Target.cs')],
         'descriptors':[x.name for x in root.glob('*.uproject')],
         'freeGiB':round(shutil.disk_usage(root).free/1024**3,1)}
    if sys.platform=='win32':
        import os
        pf=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))
        x86=Path(os.environ.get('ProgramFiles(x86)',r'C:\Program Files (x86)'))
        out['visualStudio']=[str(x) for parent in (pf,x86) for x in (parent/'Microsoft Visual Studio').glob('*/*/Common7/IDE/devenv.exe')]
        out['msvc']=[str(x) for parent in (pf,x86) for x in (parent/'Microsoft Visual Studio').glob('*/*/VC/Tools/MSVC/*/bin/Hostx64/x64/cl.exe')]
        out['windowsSDK']=[x.name for x in (x86/'Windows Kits/10/Include').glob('*') if (x/'um/Windows.h').is_file()]
    out['advice']=[]
    if sys.platform=='win32':
        if not out['msvc'] and not tools['cl']:
            out['advice'].append('No MSVC detected. Check the Visual Studio C++ game workload or a custom installation path.')
        if not out['windowsSDK']:
            out['advice'].append('No Windows SDK headers detected under the standard Kits folder.')
    if not tools['dotnet'] and not any((Path(e)/'Engine/Binaries/ThirdParty/DotNet').is_dir() for e in versions):
        out['advice'].append('Check the bundled .NET runtime or the dotnet command on PATH.')
    if not out['targets']:
        out['advice'].append('Check Source/*.Target.cs before generating editor projects. A standalone plugin may have none.')
    if not out['engines']:
        out['advice'].append('Set UE_ROOT for a nonstandard engine installation.')
    for f in root.glob('*.uproject'):
        if f.is_symlink():
            continue
        try:
            expected=json.loads(f.read_text(encoding='utf-8-sig')).get('EngineAssociation','')
        except (ValueError,AttributeError):
            out['advice'].append('Inspect descriptor JSON: '+f.name)
            continue
        if re.fullmatch(r'5\.\d+',str(expected)) and expected not in versions.values():
            out['advice'].append(f'No matching UE {expected} Build.version detected. Check the descriptor association and installed toolchain.')
    return out


def optimize(root,info):
    edges=info['graphs']['Files']
    incoming=pi.reverse(edges)
    rows=[]
    for f,deps in edges.items():
        data=uc.strip_comments(review.source(root,f).read_text(encoding='utf8',errors='replace'))
        includes=pi.INCLUDE.findall(data)
        for inc,count in Counter(includes).items():
            if count>1:
                rows.append([f,'DUP-INCLUDE',inc,'Check conditional branches before removing duplicate includes.'])
        if not f.endswith(('.h','.hpp')):
            continue
        users=len(pi.reach(incoming,f))
        if users:
            rows.append([f,'REBUILD',users,'Potentially affected translation units and headers'])
        for dep in deps:
            stem=Path(dep).stem
            name=r'\b([AUF]?'+re.escape(stem)+r')\b'
            code=pi.INCLUDE.sub('',data)
            hits=list(re.finditer(name,code))
            if hits and all(re.match(r'\s*[*&]',code[m.end():]) for m in hits):
                rows.append([f,'FORWARD',dep,'Only pointer/reference uses detected. Check macros, inline bodies and required complete types.'])
    for module,targets in info['graphs']['Modules'].items():
        if targets:
            rows.append([module,'MODULE-FANOUT',len(targets),'Review public dependencies and includes: '+', '.join(targets)])
    for name,item in info['methods'].items():
        if item['complexity']>10 or item['depth']>4:
            rows.append([item['file'],'SPLIT',name,'Extract independent decisions into helpers.'])
    return rows


def category(row):
    text=row['message'].lower()
    if any(w in text for w in ('replicat','rpc','multicast','doreplifetime','onrep','[sync','[authority','[owner','[late-join','[net-size')):
        return 'network'
    if any(w in text for w in ('[gc','[null','[index','[lifetime','[leak','[delegate','[timer','[init','pointer','[thread','[widget')):
        return 'lifetime'
    if any(w in text for w in ('[tick','[loop','[cast','[duplicate','[unused','[ast')):
        return 'performance'
    if any(w in text for w in ('include','[cycle','[dependency','[plugin','[link-')):
        return 'dependencies'
    return 'cpp/reflection'


def full(project,version='auto',types=False,ast=False,api_db=None,**options):
    root=review.root_of(project)
    result=uc.scan(project,types,version,ast,**options)
    info=pi.index(root)
    if api_db:
        import ue_api
        extra=ue_api.check(root,api_db,result['version'])
        result=review.subset(result,result['findings']+extra)
    report=doctor(root)
    asset_summary={'status':'no Content folder'}
    if (root/'Content').is_dir():
        audit=asset_checks.audit(root)
        asset_summary={k:len(v) for k,v in audit.items() if k not in ('note','bytesByFolder')}
        asset_summary['status']='inspected'
    categories={k:{'error':0,'warning':0} for k in ('cpp/reflection','dependencies','network','lifetime','performance')}
    for row in result['findings']:
        categories[category(row)][row['level']]+=1
    risks=optimize(root,info)
    score=max(0,100-5*result['errors']-result['warnings']-2*sum(x[1]=='SPLIT' for x in risks))
    result['suite']=dict(codeScore=score,checks=categories,assets=asset_summary,doctor=report,
                         optimization=risks,clang=bool(types or ast),apiIndex=bool(api_db),
                         build='not run',engineHeaderTool='not run')
    return result


def summary(report,cz=False):
    suite=report['suite']
    out=[('Skóre kódu' if cz else 'Code score')+f"  {suite['codeScore']}/100",
         'UE build a UHT nebyly spuštěny.' if cz else 'Engine build and UHT were not run.']
    for name,counts in suite['checks'].items():
        out.append(f"{name:18} {counts['error']} "+('chyb' if cz else 'errors')+f"   {counts['warning']} "+('varování' if cz else 'warnings'))
    out.append('Assets  '+json.dumps(suite['assets']))
    out.append('Clang  '+str(suite['clang'])+'    API  '+str(suite['apiIndex']))
    out.extend(suite['doctor']['advice'])
    out.extend('  '.join(map(str,row)) for row in suite['optimization'][:30])
    return '\n'.join(out)


def handoff(root,report,previous=None):
    rows=sorted(report['findings'],key=lambda x:(x['level']!='error',category(x)!='dependencies'))
    new,gone=review.compare(report,previous) if previous is not None else ([],0)
    context=review.prompt(root,report,rows)
    original=sum(len(t) for t in uc.Project(root).files.values())
    text=(f"# UE {report['version']} handoff\n\n"
          f"{report['modules']} modules, {report['files']} sources, {report['errors']} errors, {report['warnings']} warnings.\n"
          + (f'{len(new)} new and {gone} resolved findings since the supplied baseline.\n' if previous is not None else '')+
          "Start with missing includes and declarations. Verify each finding, preserve unrelated edits, then rescan. "
          "Confirm changes with an engine build when available.\n\n"+context)
    if 'suite' in report:
        text+='\n\n'+summary(report).split('Assets')[0]
        if report['suite']['optimization']:
            text+='\nReview optimization candidates (verify before editing):\n'
            text+='\n'.join(' '.join(map(str,row))[:240] for row in report['suite']['optimization'][:5])
    if new:
        text+='\nNew findings since baseline:\n'+'\n'.join((row['location']+' '+row['message'])[:250] for row in new[:8])
    return dict(text=text,estimatedSourceTokens=(original+2)//3,estimatedHandoffTokens=(len(text)+2)//3,
                new=new,resolved=gone)


def export_ai(root,folder,report,previous=None):
    folder=Path(folder)
    data=handoff(root,report,previous)
    names=sorted({p.name for p in uc.Project(root).modules})
    instructions=(f"# Working on UE {report['version']}\n\n"
                  f"Modules: {', '.join(names)}. Read HANDOFF.md for current diagnostics.\n"
                  "Check changes with the local Unreal Check scanner. Review new findings before committing. "
                  "Keep generated headers last. Check replication registration and RPC implementations. "
                  "Separate static warnings from confirmed build failures. Do not edit generated files.\n")
    folder.mkdir(parents=True,exist_ok=False)
    for name in ('CLAUDE.md','AGENTS.md'):
        (folder/name).write_text(instructions,encoding='utf8')
    (folder/'HANDOFF.md').write_text(data.pop('text'),encoding='utf8')
    (folder/'report.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    return data
