"""Offline advisory checks. Never evaluate project scripts."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import symbol_checks
import re
from graphlib import TopologicalSorter, CycleError

INCLUDE = re.compile(r'^\s*#\s*include\s*["<]([^">\n]+)[">]', re.M)
METHOD = re.compile(r'\b(\w+)::(\w+)\s*\(([^(){};]*)\)(?:\s*(const\b))?(?:\s*noexcept\b)?\s*\{')
MODULES = {'Blueprint/UserWidget.h':'UMG', 'EnhancedInputComponent.h':'EnhancedInput',
           'EnhancedInputSubsystems.h':'EnhancedInput', 'NiagaraComponent.h':'Niagara',
           'GameplayTagContainer.h':'GameplayTags', 'HttpModule.h':'HTTP',
           'AIController.h':'AIModule', 'NavigationSystem.h':'NavigationSystem',
           'InputAction.h':'EnhancedInput', 'Net/UnrealNetwork.h':'Engine'}
STRINGS = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'')


def signature(params, const, arguments):
    types = []
    # Commas inside UPARAM(ref) or a default such as FVector(1,1,1) do not separate parameters.
    params = re.sub(r'\([^()]*\)', '()', re.sub(r'\bUPARAM\s*\([^()]*\)', '', params))
    for arg in arguments(params):
        if arg == 'void':
            continue
        # Drop a trailing parameter name, retaining unnamed types.
        match = re.match(r'(.+?[\s*&>])(\w+)$', arg)
        if match and match[1].strip() not in ('const','unsigned','signed','struct','class','long'):
            arg = match[1]
        # The header may say m0::Page or class UAnim* where the .cpp says Page or UAnim*.
        arg = re.sub(r'\b(?:class|struct|enum)\s+|\b\w+\s*::\s*|::\s*', '', arg).strip()
        arg = re.sub(r'^(\w+)\s+const\b', r'const \1', arg)       # FVector const& is const FVector&
        arg = re.sub(r'\bint\b', 'int32', arg)
        # A const on the parameter itself is not part of the function type.
        if '*' not in arg and '&' not in arg:
            arg = re.sub(r'^const\s+|\s+const$', '', arg)
        arg = re.sub(r'\*\s*const$', '*', arg)
        types.append(re.sub(r'\s+', '', arg))
    return tuple(types), bool(const)


def analyze(p, version, api):
    def warn(f, pos, code, message):
        p.say('warning', f, sources[f], pos, f'[{code}] {message}')

    sources = dict(p.files)
    builds = {}
    modules = {}
    for folder in p.modules:
        for f in folder.glob('*.Build.cs'):
            modules[folder] = f.name[:-9]
            sources[f] = api.strip_comments(f.read_text(encoding='utf-8-sig',errors='replace'))
            builds[folder] = sources[f]
    plugins = {}
    projects = []
    for f in api.walk(p.root):
        if f.suffix not in ('.uplugin','.uproject'):
            continue
        sources[f] = f.read_text(encoding='utf-8-sig', errors='replace')
        try:
            data = json.loads(sources[f])
            if not isinstance(data, dict):
                raise ValueError('expected an object')
        except ValueError as exc:
            warn(f,0,'DESCRIPTOR',f'Check descriptor JSON ({exc})')
            continue
        if f.suffix == '.uplugin':
            plugins[f.stem] = f
        projects.append((f,data))
    if not version or version == 'auto':
        version = next((str(d.get('EngineAssociation','')) for f,d in projects
                        if f.suffix == '.uproject' and d.get('EngineAssociation')), '')
        if not re.fullmatch(r'5\.\d+(?:\.\d+)?', version):
            version = ''
    elif not re.fullmatch(r'5\.\d+(?:\.\d+)?', version):
        raise ValueError('Expected UE version 5.x or auto')
    minor = int(version.split('.')[1]) if version else -1
    for f,d in projects:
        seen = set()
        for item in d.get('Plugins',[]) if isinstance(d.get('Plugins'),list) else []:
            name = item.get('Name') if isinstance(item,dict) else None
            if not isinstance(name,str) or not name:
                warn(f,0,'PLUGIN','Plugin entry needs a name')
                continue
            pos = max(0,sources[f].find('"'+name+'"'))
            if name in seen or not isinstance(item.get('Enabled'),bool):
                warn(f,pos,'PLUGIN',f'{name}: duplicate entry or missing boolean Enabled')
            seen.add(name)
            if item.get('Enabled') and name not in plugins and not item.get('Optional'):
                warn(f,pos,'PLUGIN-EXTERNAL',f'{name}: no local descriptor. Verify engine or external installation.')
            if item.get('Enabled') is False and name in plugins:
                provided = {n for folder,n in modules.items() if plugins[name].parent in folder.parents}
                for folder,script in builds.items():
                    if plugins[name].parent not in folder.parents and provided.intersection(re.findall(r'"(\w+)"',script)):
                        warn(f,pos,'PLUGIN',f'{name} disabled but referenced by {modules[folder]}')
    index = defaultdict(list)
    for f in p.files:
        index[f.name].append(f)
    graph = defaultdict(dict)
    classes, definitions, duplicates = {}, defaultdict(list), {}
    masked = {f:STRINGS.sub(api.blank,t) for f,t in p.files.items()}
    for f,t in p.files.items():
        owner = p.owner[f]
        deps = set(re.findall(r'"([\w.]+)"',builds[owner]))
        for m in INCLUDE.finditer(t):
            name = m[1].replace('\\','/')
            if name.endswith('.generated.h'):
                continue
            targets = [x for x in index[Path(name).name] if x.as_posix().endswith('/'+name)]
            local = [x for x in targets if p.owner[x]==owner]
            direct = Path(api.os.path.normpath(f.parent/name))
            choices = [direct] if direct in p.files else local or targets
            need = MODULES.get(name)
            if len(choices)==1:
                target = choices[0]
                graph[f][target] = m.start(1)
                need = modules[p.owner[target]]
            elif not choices and (name.startswith(('./','../')) or name.split('/')[0] in modules.values()):
                warn(f,m.start(1),'INCLUDE',f'Cannot resolve project header {name}. Check spelling and include paths.')
            if need and need != modules[owner] and need not in deps and 'ModuleRules' in builds[owner]:
                warn(f,m.start(1),'DEPENDENCY',f'Check {need} in {modules[owner]}.Build.cs dependency lists ({name})')
        s = masked[f]
        for c in api.REFLECTED.finditer(s):
            classes[c[3]] = (f,c.end(),api.block(s,c.end()-1),c[4])
        for c in re.finditer(r'^[ \t]*(?:class|struct)\s+(?:\w+_API\s+)?(\w+)\s*(?:final\s*)?(?::\s*public\s+(\w+)[^{;]*)?\{',s,re.M):
            if c[1] not in classes:
                classes[c[1]] = (f,c.end(),api.block(s,c.end()-1),c[2])
        for m in METHOD.finditer(s):
            definitions[m[1]].append((f,m,api.block(s,m.end()-1)))
        for threshold,regex,tip in [
            (1,r'\bANY_PACKAGE\b','Use a qualified object path or an explicit outer.'),
            (5,r'\.SetNum(?:Uninitialized|Zeroed)?\s*\([^,;]+,\s*(?:true|false)\s*\)','For TArray check the EAllowShrinking overload.')]:
            if minor >= threshold:
                for m in re.finditer(regex,s):
                    warn(f,m.start(),'UE-VERSION',f'UE {version}: {tip}')
        for code,regex,tip in [
            ('NULL',r'\b(\w+)\s*=\s*(?:nullptr|NULL)\s*;\s*\1\s*->','Null dereference. Initialize or guard the pointer.'),
            ('LIFETIME',r'\bdelete\s+(\w+)\s*;\s*(?:delete\s+\1\b|\1\s*->)','Pointer reused immediately after delete.'),
            ('INDEX',r'\b(\w+)\s*\[\s*(?:-1|\1\.Num\(\))\s*\]','Check index with IsValidIndex before access.'),
            ('LOOP',r'\b(?:while\s*\(\s*(?:true|1)\s*\)|for\s*\(\s*;\s*;\s*\))\s*\{','Unbounded loop. Check the exit path.'),
            ('GC-NEW',r'\bnew\s+(?:UObject|AActor|UActorComponent)\b','Use the appropriate Unreal object factory.')]:
            for m in re.finditer(regex,s):
                if code=='LOOP' and re.search(r'\b(break|return|throw|goto)\b',api.block(s,m.end()-1)):
                    continue
                warn(f,m.start(),code,tip)
    # Remove one offending edge per cycle to allow independent cycles to surface.
    for _ in range(100):
        try:
            TopologicalSorter(graph).prepare()
            break
        except CycleError as exc:
            cycle = exc.args[1]
            a,b = cycle[1],cycle[0]
            warn(a,graph[a].pop(b),'CYCLE','Consider forward declarations: '+' <- '.join(x.name for x in cycle))
    symbols = Counter(word for code in masked.values() for word in re.findall(r'\b\w+\b',code))
    for cls,(header,base,body,parent) in classes.items():
        fields = {m[3] for m in api.PROPERTY.finditer(body) if re.search(r'\bReplicated(?:Using)?\b',m[1])}
        rpcs = {m[4]:m[1] for m in api.FUNCTION.finditer(body) if re.search(r'\b(Server|Client|NetMulticast)\b',m[1])}
        for m in re.finditer(r'^[ \t]*(?:TObjectPtr<\w+>|[UA][A-Z]\w*\s*\*)\s*(\w+)\s*(?:=[^;]*)?;',body,re.M):
            prefix = body[:m.start()].rstrip()
            if prefix.count('{')==prefix.count('}') and prefix.count('(')==prefix.count(')') and 'AddReferencedObjects' not in body and not re.search(r'UPROPERTY\s*\([^;{}]*\)$',prefix):
                warn(header,base+m.start(),'GC',f'{m[1]}: check ownership. Use a reflected strong reference or a weak pointer as appropriate.')
        for m in re.finditer(r'\bprivate\s*:(.*?)(?=\b(?:public|protected)\s*:|\Z)',body,re.S):
            for fn in re.finditer(r'(?:^|;)\s*(?:static\s+)?\w+\s+(\w+)\s*\([^;{}]*\)\s*;',m[1]):
                name=fn[1]
                if name.endswith(('_Implementation','_Validate')):      # called by the generated code
                    continue
                if symbols[name]==1+sum(x[1][2]==name for x in definitions[cls]):
                    warn(header,base+m.start(1)+fn.start(1),'UNUSED',f'No other references to private {name} found. Check external callers.')
        for f,m,code in definitions[cls]:
            name = m[2]
            declared = list(re.finditer(r'\b'+name+r'\s*\(((?:[^(){};]|\([^(){};]*\))*)\)(?:\s*(const\b))?(?:\s*override\b)?(?:\s*final\b)?\s*;',body))
            if declared and signature(m[3],m[4],api.arguments) not in [signature(x[1],x[2],api.arguments) for x in declared]:
                warn(f,m.start(),'SIGNATURE',f'{cls}::{name}: compare parameter types and const with {header.name}')
            if declared and name!=cls:
                def return_type(text,pos):
                    part=text[:pos].split('\n')[-1].strip()
                    part=re.sub(r'^.*[;{}:)]\s*','',part)
                    part=re.sub(r'^(?:(?:static|virtual|inline|FORCEINLINE|\w+_API)\s+)+','',part)
                    part=re.sub(r'\bint\b','int32',part)
                    return part if re.fullmatch(r'\w+[*&]?',part) else ''
                actual=return_type(masked[f],m.start())
                expected={return_type(body,d.start()) for d in declared}
                if actual and '' not in expected and actual not in expected:
                    warn(f,m.start(),'SIGNATURE',f'{cls}::{name}: compare return type {actual} with {header.name}')
            if name==cls and (fields or rpcs):
                if re.search(r'\bbReplicates\s*=\s*false|SetReplicates\(\s*false',code):
                    warn(f,m.start(),'REPLICATION',f'{cls}: constructor disables replication. Check network setup.')
                elif parent=='AActor' and not re.search(r'bReplicates\s*=|SetReplicates\s*\(',code):
                    warn(f,m.start(),'REPLICATION',f'{cls}: check whether actor replication is enabled elsewhere.')
            key = re.sub(r'\s+',' ',code.strip())
            if len(key)>90 and key.count(';')>=3:
                if key in duplicates:
                    warn(f,m.start(),'DUPLICATE',f'Body matches {duplicates[key]}. Consider extracting a helper.')
                duplicates[key] = cls+'::'+name
            for alloc in re.finditer(r'\b(\w+)\s*=\s*new\s+\w+',code):
                if not re.search(r'\b'+alloc[1]+r'\b',code[alloc.end():]):
                    warn(f,m.end()+alloc.start(),'LEAK','Allocation has no subsequent use here. Check ownership or use RAII.')
            tick = name in ('Tick','TickComponent','NativeTick')
            if tick:
                for call in re.finditer(r'\b(GetAllActorsOfClass|GetAllActorsWithTag|SpawnActor|NewObject|LoadObject|LoadSynchronous|Sleep|FlushRenderingCommands|LoadFileToString)\b|\bnew\s+\w+',code):
                    warn(f,m.end()+call.start(),'TICK',f'{call[0]} per tick: check blocking, caching or pooling.')
                if len(re.findall(r'\bCast\s*<',code))>=3:
                    warn(f,m.start(),'CAST','Repeated casts in Tick. Consider caching stable references.')
            for rpc,attrs in rpcs.items():
                if re.search(r'\b'+rpc+r'\s*\(',code):
                    if tick and re.search(r'\bReliable\b',attrs):
                        warn(f,m.start(),'RPC-RATE',f'{rpc}: avoid sending a reliable RPC every frame.')
                    if re.search(r'\bNetMulticast\b',attrs) and 'HasAuthority' not in code and not name.startswith('Server'):
                        warn(f,m.start(),'AUTHORITY',f'{rpc}: verify server call site for multicast.')
                if re.search(r'\b'+rpc+r'_Implementation\s*\(',code):
                    warn(f,m.start(),'RPC-DIRECT',f'{rpc}: direct implementation call bypasses RPC dispatch.')
            for field in fields:
                if re.search(r'\b'+field+r'\s*(?:[+\-*/]?=(?!=)|\+\+|--)',code):
                    client = 'Client' in rpcs.get(name.removesuffix('_Implementation'),'')
                    if client or (tick and 'HasAuthority' not in code):
                        warn(f,m.start(),'SYNC',f'{field}: verify authority and client prediction before changing replicated state.')
    symbol_checks.check(classes, definitions, masked, signature, api, warn)
    return version or 'unknown'
