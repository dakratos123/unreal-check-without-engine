"""Portable project index, source packs and sandboxed replacement previews."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import re
import tempfile

import unreal_check as uc
from analysis_rules import INCLUDE, METHOD, STRINGS
import ue_review as review


def reach(edges,start):
    todo=[start]
    done=set()
    while todo:
        key=todo.pop()
        if key not in done:
            done.add(key)
            todo.extend(edges.get(key,()))
    return sorted(done-{start})


def reverse(edges):
    result={name:set() for name in edges}
    for name,deps in edges.items():
        for dep in deps:
            result.setdefault(dep,set()).add(name)
    return result


def index(root):
    project=uc.Project(root)
    if not project.files:
        raise ValueError('No C++ sources under a Build.cs module')
    rel=lambda f:f.relative_to(project.root).as_posix()
    byname=defaultdict(list)
    files={rel(f):set() for f in project.files}
    modules={rel(f):set() for f in project.modules}
    names={}
    classes=defaultdict(set)
    calls=defaultdict(set)
    stats={}
    methods=[]
    short=defaultdict(set)
    lines=0
    for f in project.files:
        byname[f.name].append(f)
    for f,t in project.files.items():
        lines+=len(t.splitlines())
        owner=rel(project.owner[f])
        for inc in INCLUDE.findall(t):
            hits=[x for x in byname[Path(inc).name] if x.as_posix().endswith('/'+inc)]
            local=[x for x in hits if project.owner[x]==project.owner[f]]
            if len(local or hits)==1:
                other=(local or hits)[0]
                files[rel(f)].add(rel(other))
                dep=rel(project.owner[other])
                if owner!=dep:
                    modules[owner].add(dep)
        s=STRINGS.sub(uc.blank,t)
        for c in re.finditer(r'\b(?:class|struct)\s+(?:\w+_API\s+)?(\w+)\s*(?:final\s*)?(?::\s*public\s+(\w+)[^{;]*)?\{',s):
            classes[c[1]]
            if c[2]:
                classes[c[1]].add(c[2])
        for m in METHOD.finditer(s):
            name=m[1]+'::'+m[2]
            short[m[2]].add(name)
            names[name]=rel(f)
            methods.append((name,m[1],uc.block(s,m.end()-1)))
    for name,cls,code in methods:
        complexity=1+len(re.findall(r'\b(?:if|for|while|case|catch)\b|&&|\|\||\?',code))
        depth=peak=0
        for brace in re.findall('[{}]',code):
            depth+=1 if brace=='{' else -1
            peak=max(depth,peak)
        stats[name]={'complexity':complexity,'depth':peak,'file':names[name]}
        calls[name]
        for target in re.findall(r'\b((?:\w+::)?\w+)\s*\(',code):
            if target in names:
                calls[name].add(target)
            elif cls+'::'+target in names:
                calls[name].add(cls+'::'+target)
            elif len(short.get(target,()))==1:
                calls[name].update(short[target])
        for target in calls[name]:
            other=target.split('::')[0]
            if other!=cls:
                classes[cls].add(other)
    graphs={}
    for title,edges in [('Files',files),('Modules',modules),('Classes',classes),('Methods',calls)]:
        graphs[title]={k:sorted(v) for k,v in sorted(edges.items())}
    return dict(graphs=graphs,methods=stats,lines=lines,definitions=len(methods))


def markdown(info,report):
    graphs=info['graphs']
    risks=sum(x['complexity']>10 or x['depth']>4 for x in info['methods'].values())
    score=max(0,100-5*report['errors']-report['warnings']-2*risks)
    out=['# Unreal project overview','',f"{info['lines']} lines · {info['definitions']} method definitions",
         f"{report['errors']} errors · {report['warnings']} warnings · {risks} complex methods",
         f'Heuristic score {score}/100 (−5 per error, −1 per warning, −2 per complex method).',
         '', '## Methods by estimated complexity','']
    for name,x in sorted(info['methods'].items(),key=lambda entry:-entry[1]['complexity']):
        out.append(f"- `{name}` · {x['complexity']} paths · depth {x['depth']} · `{x['file']}`")
    for title,g in graphs.items():
        out+=['',f'## {title} ({len(g)})','']
        for k,v in g.items():
            out.append('- `'+k+'`'+(' → '+', '.join('`'+x+'`' for x in v) if v else ''))
    return '\n'.join(out)


def graph(info):
    # All project-derived text enters the DOM via textContent.
    return MAP.replace('__DATA__',json.dumps(info).replace('<','\\u003c'))


MAP="""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>Unreal Check | Project map</title>
<style>
body{background:#101923;color:#edf6ff;font:16px/1.6 system-ui;margin:5% auto;width:min(92%,1150px)}
small,b{color:#85e6cd}h1{font-size:clamp(23px,4vw,36px);line-height:1.2;overflow-wrap:anywhere}
button,input,select{font:inherit;color:inherit;background:#203449;padding:9px;border:1px solid #496378;
border-radius:8px;max-width:100%;margin:3px;box-sizing:border-box;overflow-wrap:anywhere}
button{cursor:pointer;text-align:left}button:hover,button:focus{border-color:#85e6cd}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(270px,100%),1fr));gap:16px}
section{padding:18px;border-radius:12px;background:#172534;overflow-wrap:anywhere}
section button{display:block;width:98%}p{color:#b4cadf}#list{max-height:180px;overflow:auto}
</style><small>UNREAL CHECK &nbsp; / &nbsp; PROJECT MAP</small>
<h1 id="title"></h1><p id="stat"></p>
<select aria-label="Graph" id="mode"></select><input id="query" placeholder="Find a node" aria-label="Find a node">
<div id="list"></div><p>Choose a node to explore its direct relationships and transitive impact. Calls are inferred from names.</p>
<main><section><b>← Direct users</b><div id="incoming"></div></section>
<section><b>Direct dependencies →</b><div id="outgoing"></div></section>
<section><b>Potential impact</b><div id="impact"></div></section></main>
<script>
const data=__DATA__, el=id=>document.getElementById(id);
let g,rev,nodes;
function draw(id,keys){
 const box=el(id);box.replaceChildren();
 if(!keys.length)box.textContent='None';
 for(const key of keys){
  const btn=document.createElement('button');btn.textContent=key;
  btn.onclick=()=>show(key);box.append(btn);
 }
}
function show(key){
 el('title').textContent=key||'No indexed nodes';
 const m=el('mode').value==='Methods'&&data.methods[key];
 el('stat').textContent=m?m.file+' · complexity '+m.complexity+' · nesting '+m.depth:data.lines+' lines · '+data.definitions+' method definitions';
 draw('incoming',rev.get(key)||[]);draw('outgoing',g.get(key)||[]);
 const todo=[key], seen=new Set();
 while(todo.length){const v=todo.pop();if(seen.has(v))continue;seen.add(v);for(const n of rev.get(v)||[])todo.push(n)}
 seen.delete(key);draw('impact',[...seen].sort());
}
function search(){draw('list',nodes.filter(k=>k.toLowerCase().includes(el('query').value.toLowerCase())).slice(0,100))}
function init(){
 g=new Map(Object.entries(data.graphs[el('mode').value]));rev=new Map();
 for(const [a,edges] of g)for(const b of edges){if(!rev.has(b))rev.set(b,[]);rev.get(b).push(a)}
 nodes=[...new Set([...g.keys(),...rev.keys()])].sort();el('query').value='';search();show(nodes[0]);
}
for(const k of Object.keys(data.graphs))el('mode').add(new Option(k,k));
el('mode').onchange=init;el('query').oninput=search;init();
</script></html>"""


def packs(root,info,focus,budget):
    if not 256<=budget<=1000000:
        raise ValueError('Choose an estimated token budget of 256 to 1000000')
    files=info['graphs']['Files']
    node=info['methods'].get(focus,{}).get('file',focus)
    if node not in files:
        raise ValueError('Choose an indexed project-relative file or Class::Method')
    selected=[node]+sorted(set(files[node])|reverse(files)[node])
    if focus in info['methods']:
        calls=info['graphs']['Methods']
        for method in set(calls[focus])|reverse(calls)[focus]:
            selected.append(info['methods'][method]['file'])
    limit=3*budget
    chunk=''
    for path in dict.fromkeys(selected):
        text=review.source(root,path).read_text(encoding='utf-8-sig')
        label='\n## '+path+'\n'
        if len(label)>limit//2:
            raise ValueError('Increase budget for long paths')
        if len(chunk)+len(label)+min(len(text),128)>limit:
            yield chunk
            chunk=''
        chunk+=label
        pos=0
        while pos<len(text):
            room=limit-len(chunk)
            chunk+=text[pos:pos+room]
            pos+=room
            if pos<len(text):
                yield chunk
                chunk=label
    if chunk:
        yield chunk


def candidate(root,target,replacement):
    """Scan an isolated source mirror. No subprocess, project scripts or compiler."""
    root=Path(root).resolve()
    src=review.source(root,target)
    if src.suffix not in uc.SOURCES or src not in uc.Project(root).files:
        raise ValueError('Choose an existing indexed C++ file')
    before=src.read_bytes()
    after=Path(replacement).read_bytes()
    if not after.strip() or b'\x00' in after or before==after:
        raise ValueError('Expected changed nonempty UTF-8 C++ text')
    after.decode('utf-8-sig')
    old=uc.scan(root)
    with tempfile.TemporaryDirectory() as work:
        for f in uc.walk(root):
            if f.suffix not in uc.SOURCES+('.cs','.uproject','.uplugin'):
                continue
            if f.is_symlink():
                raise ValueError('Replacement review does not follow symlinks')
            dest=Path(work)/f.relative_to(root)
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(after if f==src else f.read_bytes())
        new=uc.scan(work)
    return [(src.relative_to(root).as_posix(),before,after)],review.compare(new,old)[0]
