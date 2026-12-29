"""Read-only game development checks. Only explicit exports write new files."""
import csv
from collections import Counter, defaultdict
from pathlib import Path
import math
import re
import statistics
import json

import unreal_check as uc
from analysis_rules import STRINGS
import project_insights as pi
import ue_review as review


def blueprint(text):
    """Analyze the execution pins in a selection copied from a Blueprint graph."""
    nodes={}
    current=None
    depth=0
    for line in text.splitlines():
        s=line.strip()
        if s.startswith('Begin Object'):
            depth+=1
            if depth==1:
                name=re.search(r'\bName="([^"]+)"',s)
                current=None
                if name:
                    current=name[1]
                    if current in nodes:
                        raise ValueError('Paste one graph selection at a time')
                    nodes[current]=[s]
        elif s=='End Object':
            depth-=1
            if depth==0:
                current=None
        elif current and depth==1:
            nodes[current].append(s)
    if not nodes or depth:
        raise ValueError('Copy whole Blueprint nodes in Unreal Editor and paste their text.')
    graph={k:set() for k in nodes}
    findings=[]
    dangling=set()
    branches=0
    for name,rows in nodes.items():
        data='\n'.join(rows)
        pins=[p for p in rows if 'CustomProperties Pin' in p]
        exec_pins=[p for p in pins if 'PinCategory="exec"' in p]
        linked=[p for p in pins if 'LinkedTo=(' in p and 'LinkedTo=()' not in p]
        if pins and not linked:
            findings.append([name,'ISOLATED','No connected pins in copied selection'])
        if exec_pins and not any(p in linked and 'EGPD_Output' not in p for p in exec_pins) and any(
                'EGPD_Output' not in p for p in exec_pins):
            findings.append([name,'NO-EXEC','No visible incoming execution link'])
        if 'K2Node_IfThenElse' in rows[0]:
            condition=next((p for p in pins if 'PinName="Condition"' in p),None)
            if condition and condition not in linked and 'bOrphanedPin=True' not in condition:
                value=re.search(r'\bDefaultValue="(true|false)"',condition,re.I)
                if value:
                    findings.append([name,'CONSTANT-BRANCH',
                        'Condition is '+value[1].lower()+' in this selection. Check for a missing connection.'])
        for pin in linked:
            match=re.search(r'LinkedTo=\(([^)]*)\)',pin)
            targets=re.findall(r'(\w+)\s+[0-9A-Fa-f]{32}',match[1]) if match else []
            dangling.update(set(targets)-nodes.keys())
            if pin in exec_pins and 'EGPD_Output' in pin:
                graph[name].update(set(targets)&nodes.keys())
        if re.search(r'MemberName="(?:ReceiveTick|Tick)"',data):
            findings.append([name,'TICK','Check whether this event needs to run every frame'])
        if 'K2Node_CustomEvent' in data:
            flags=re.search(r'FunctionFlags=(\d+)',data)
            bits=int(flags[1]) if flags else 0
            if bits & 0x40:
                mode='server' if bits & 0x200000 else 'client' if bits & 0x1000000 else 'multicast' if bits & 0x4000 else 'network'
                findings.append([name,'RPC',mode+' event. Check owner, authority and call frequency'])
        if 'bOrphanedPin=True' in data or 'ErrorMsg=' in data:
            findings.append([name,'REFERENCE','Check orphaned pins or compiler messages'])
        branches+=max(0,len([p for p in exec_pins if 'EGPD_Output' in p])-1)
    from graphlib import TopologicalSorter,CycleError
    try:
        TopologicalSorter(graph).prepare()
    except CycleError as exc:
        findings.append([exc.args[1][0],'EXEC-CYCLE','Check loop exit or latent break: '+' <- '.join(exc.args[1])])
    return dict(nodes=len(nodes),executionEdges=sum(map(len,graph.values())),branches=branches,
                outsideSelection=sorted(dangling),findings=findings)


def profile(path,baseline=None):
    """Summarize exported frame times. Each numeric sample represents one frame."""
    aliases={'frame':('framems','frametime','frametimems','frameelapsedtime'),
             'fps':('fps','framerate'),'gpu':('gpums','gputime','gputimems','gpu'),
             'cpu':('cpums','cputime','gamethread','gamethreadms','gamethreadtime'),
             'ram':('rammb','usedphysicalmb'),'vram':('vrammb','usedvideomemorymb')}
    tracks=defaultdict(list)
    skipped=0
    with Path(path).open(encoding='utf-8-sig',errors='replace',newline='') as stream:
        sample=stream.readline()
        stream.seek(0)
        data=csv.DictReader(stream,delimiter=';' if sample.count(';')>sample.count(',') else ',')
        names={re.sub('[^a-z0-9]','',n.lower()):n for n in data.fieldnames or []}
        fields={k:next((names[x] for x in options if x in names),None) for k,options in aliases.items()}
        fields.update({n:n for n in names.values() if n.startswith('Fn:')})
        for row in data:
            # Unreal repeats the header at the end and adds a line of [metadata].
            if any(v and v==k for k,v in row.items() if k) or str(next(iter(row.values()),'')).startswith('['):
                break
            values={}
            for key,field in fields.items():
                if field and row.get(field):
                    try:
                        v=float(row[field].replace(',','.'))
                        if math.isfinite(v) and v>=0:
                            values[key]=v
                    except ValueError:
                        pass
            dt=values.get('frame') or (1000/values['fps'] if values.get('fps') else 0)
            if not dt:
                skipped+=1
                continue
            values['frame']=dt
            for key,v in values.items():
                tracks[key].append(v)
    frame=tracks['frame']
    if not frame:
        raise ValueError('Expected FrameMs, FrameTime or FPS in a CSV header')
    def stats(x):
        return dict(mean=round(statistics.fmean(x),3),peak=round(max(x),3),p95=round(sorted(x)[math.ceil(.95*len(x))-1],3))
    step=max(1,math.ceil(len(frame)/60))
    result=dict(frames=len(frame),skipped=skipped,averageFPS=round(1000/statistics.fmean(frame),2),
                frameMs=stats(frame),hitchesOver50ms=sum(t>50 for t in frame),
                worstFrames=sorted(range(1,len(frame)+1),key=lambda i:-frame[i-1])[:5],
                fpsTimeline=[round(1000/statistics.fmean(frame[i:i+step]),2) for i in range(0,len(frame),step)],
                metrics={k:stats(v) for k,v in tracks.items() if k in ('cpu','gpu','ram','vram')},
                slowFunctionsMs=sorted([(k[3:],stats(v)['mean']) for k,v in tracks.items() if k.startswith('Fn:')],key=lambda x:-x[1])[:10])
    if 'cpu' in tracks and 'gpu' in tracks:
        result['investigate']='GPU passes and resolution' if statistics.fmean(tracks['gpu'])>statistics.fmean(tracks['cpu']) else 'Game thread, Tick and gameplay work'
    if baseline:
        old=profile(baseline)
        result['changeVsBaseline']={k:round(result[k]-old[k],3) for k in ('averageFPS','hitchesOver50ms')}
        result['changeVsBaseline']['p95Ms']=round(result['frameMs']['p95']-old['frameMs']['p95'],3)
    return result


def surface(root):
    project=uc.Project(root)
    if not project.files:
        raise ValueError('Choose a C++ project containing a Build.cs module')
    api=set()
    deps=set()
    texts={}
    for path,t in project.files.items():
        rel=path.relative_to(project.root).as_posix()
        texts[rel]=t.splitlines()
        if path.suffix not in ('.h','.hpp'):
            continue
        s=STRINGS.sub(uc.blank,t)
        for match in re.finditer(r'\b(class|struct)\s+(?:\w+_API\s+)?(\w+)\s*(?:final\s*)?(?::[^;{]*)?\{',s):
            body=uc.block(s,match.end()-1)
            sections=re.split(r'\b(public|private|protected)\s*:',body)
            access='public' if match[1]=='struct' else 'private'
            for i,chunk in enumerate(sections):
                if i%2:
                    access=chunk
                elif access=='public':
                    for fn in re.finditer(r'\b(\w+)\s*\(([^();{}]*)\)\s*(const\b)?\s*(?:override\s*)?[;{]',chunk):
                        if fn[1] not in ('UFUNCTION','UPROPERTY','GENERATED_BODY','return','if','for'):
                            prefix=chunk[:fn.start()].split('\n')[-1].split(';')[-1].strip()
                            api.add(f"{match[2]}::{fn[1]}({ ' '.join(fn[2].split()) }) {fn[3] or ''} -> {prefix}")
    for mod in project.modules:
        for cs in mod.glob('*.Build.cs'):
            t=uc.strip_comments(cs.read_text(encoding='utf-8-sig',errors='replace'))
            texts[cs.relative_to(project.root).as_posix()]=t.splitlines()
            for group in re.findall(r'\w*DependencyModuleNames[^;]+;',t):
                deps.update(cs.name+' / '+x for x in re.findall(r'"(\w+)"',group))
    return api,deps,texts


def guardian(root,baseline):
    import difflib
    old_api,old_deps,old=surface(baseline)
    api,deps,new=surface(root)
    before=uc.scan(baseline)
    current=uc.scan(root)
    fresh,resolved=review.compare(current,before)
    changed=[]
    for path in sorted(old.keys()|new.keys()):
        left,right=old.get(path,[]),new.get(path,[])
        if left==right:
            continue
        diff=difflib.SequenceMatcher(None,left,right)
        edits=sum(j-i+l-k for kind,i,j,k,l in diff.get_opcodes() if kind!='equal')
        changed.append(dict(path=path,changedLines=edits,largeRewrite=edits>=100 and edits>=len(left)*.6))
    result=dict(changes=changed,deletedFiles=sorted(old.keys()-new.keys()),removedOrChangedAPI=sorted(old_api-api),
                addedAPI=sorted(api-old_api),newDependencies=sorted(deps-old_deps),newFindings=fresh,resolved=resolved)
    result['repairPrompt']='Compare the proposed changes with the baseline. Verify intended API removals and dependencies. Restore unintended behavior, add regression tests, then rescan.\n'+json.dumps({k:v for k,v in result.items() if k!='changes'},ensure_ascii=False)[:5000]
    return result


def packaging(root,staged=None,log=None):
    root=review.root_of(root)
    config=root/'Config'
    findings=[]
    def config_text(name):
        p=config/name
        return '\n'.join(s for s in p.read_text(encoding='utf-8-sig',errors='replace').splitlines() if not s.lstrip().startswith((';','#'))) if p.is_file() else ''
    engine=config_text('DefaultEngine.ini')
    game=config_text('DefaultGame.ini')
    def value(key,text):
        values=re.findall(r'(?im)^\s*'+key+r'\s*=\s*([^\r\n]+)',text)
        return values[-1].strip().strip('"') if values else ''
    default=value('GameDefaultMap',engine)
    mode=value('GlobalDefaultGameMode',engine)
    build=value('BuildConfiguration',game)
    if not default:
        findings.append('Verify GameDefaultMap. No explicit project default found.')
    if not mode or mode=='None':
        findings.append('Verify GlobalDefaultGameMode and per-map overrides.')
    if 'shipping' not in build.lower():
        findings.append('Shipping configuration not confirmed in DefaultGame.ini.')
    for key in ('IncludeDebugFiles','bIncludeDebugFiles','bUseLoggingInShipping'):
        if value(key,game).lower() in ('true','1'):
            findings.append('Review '+key+' before distribution.')
    maps=set(re.findall(r'MapsToCook[^\n]*?(/Game/[\w/.-]+)',game))
    if maps and default and default.split('.')[0] not in {m.split('.')[0] for m in maps}:
        findings.append('Default map absent from explicit MapsToCook list. Check cooking rules.')
    for name in sorted(maps|{default}):
        if name.startswith('/Game/') and not (root/'Content'/(name[6:].split('.')[0]+'.umap')).is_file():
            findings.append('Missing map '+name)
    if mode.startswith('/Game/') and not (root/'Content'/(mode[6:].split('.')[0]+'.uasset')).is_file():
        findings.append('Missing GameMode asset '+mode)
    for f in uc.walk(root):
        if f.suffix=='.cpp' and not f.is_symlink():
            code=uc.strip_comments(f.read_text(encoding='utf-8-sig',errors='replace'))
            if re.search(r'\b(?:AddOnScreenDebugMessage|DrawDebug\w+|PrintString)\s*\(',code):
                findings.append('Check debug calls in '+f.relative_to(root).as_posix())
    report=dict(defaultMap=default,gameMode=mode,configuration=build,review=findings)
    if staged:
        folder=Path(staged).resolve()
        if not folder.is_dir():
            raise ValueError('Missing packaged directory')
        files={f.relative_to(folder).as_posix():f.stat().st_size for f in folder.rglob('*') if f.is_file() and not f.is_symlink()}
        report['packageBytes']=sum(files.values())
        report['largest']=sorted(files.items(),key=lambda x:-x[1])[:10]
        report['developerFiles']=[n for n in files if re.search(r'(?i)\.(?:pdb|cpp|h|sln|log|uproject)$|(?:^|/)(?:Intermediate|Source|\.git)/',n)]
        if not any(n.lower().endswith(('.pak','.utoc')) for n in files):
            findings.append('No .pak or .utoc found. Check loose-file packaging.')
        for name in files:
            if name.endswith('.target'):
                obj=json.loads((folder/name).read_text(encoding='utf-8-sig'))
                for dep in obj.get('RuntimeDependencies',[]):
                    target=dep.get('Path','').replace('\\','/').split('/')[-1]
                    if target and '*' not in target and not any(n.split('/')[-1].casefold()==target.casefold() for n in files):
                        findings.append('Verify runtime dependency '+target)
    if log:
        from check_suite import resolve
        from log_summary import read
        report['diagnostics']=resolve(read(Path(log)))
    return report


def assets(path):
    rows=json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(rows,list):
        raise ValueError('Expected an Unreal Check asset array')
    findings=[]
    totals=0
    materials=defaultdict(list)
    for asset in rows:
        name=asset['path']
        if asset.get('referencers')==0:
            findings.append([name,'No registry referencers. Verify dynamic loads, maps and soft references manually.'])
        if asset.get('type')=='StaticMesh':
            if not asset.get('collision'):
                findings.append([name,'Review collision and intended use'])
            if asset.get('triangles',0)>100000 and not asset.get('nanite') and asset.get('lods',0)<2:
                findings.append([name,'Dense mesh with no Nanite and no fallback LODs'])
            if asset.get('degenerateBounds'):
                findings.append([name,'Check import scale or flat bounds'])
        if 'width' in asset:
            w,h=asset['width'],asset['height']
            totals+=w*h*4
            if max(w,h)>4096 or w&(w-1) or h&(h-1):
                findings.append([name,'Review texture resolution and mip policy'])
        if asset.get('materialParent'):
            materials[asset['materialParent']].append(name)
    return dict(assets=len(rows),review=findings,rgba8BaseLevelBytes=totals,
                sharedParentCandidates={k:v for k,v in materials.items() if len(v)>1},
                note='Shared parents do not prove duplicate overrides. No deletion or asset changes.')
