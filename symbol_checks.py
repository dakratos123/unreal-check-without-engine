"""Conservative project-local checks over masked C++ method bodies."""
from collections import defaultdict
import re

DECL = re.compile(r'(?:^|(?<=[;}:]))[ \t]*(?:(?:virtual|static|explicit|inline|FORCEINLINE)\s+)*'
                  r'(?:(?:[\w:<>]+[*&]?)[ \t]+)?(\w+)\s*\(([^();{}]*)\)(?:\s*(const\b))?'
                  r'(?:\s*override\b)?(?:\s*final\b)?\s*;',re.M)
CALL = re.compile(r'(?<![.>:])\b(\w+)\s*\(')


def conditional(text,pos):
    """Inside #if, where another branch may hold the second body."""
    marks=re.findall(r'^[ \t]*#[ \t]*(if|endif)',text[:pos],re.M)
    return marks.count('if')>marks.count('endif')


def check(classes,definitions,masked,signature,api,warn):
    for cls,(header,base,body,parent) in classes.items():
        methods=definitions.get(cls,[])
        defined={}
        called=set()
        deletes=defaultdict(set)
        combined='\n'.join([body]+[code for _,_,code in methods])
        for file,m,code in methods:
            key=(m[2],signature(m[3],m[4],api.arguments))
            if key in defined and file.suffix=='.cpp' and not conditional(masked[file],m.start()) and 'inline' not in masked[file][:m.start()].split('\n')[-1]:
                warn(file,m.start(),'LINK-DUP',f'{cls}::{m[2]} also defined in {defined[key].name}. Check target guards and duplicate symbols.')
            defined[key]=file
            called.update(CALL.findall(code))
            for var in re.findall(r'\bdelete\s+(\w+)\s*;',code):
                if not re.search(r'\b'+var+r'\s*=(?!=)',code):
                    deletes[m[2]].add(var)
        for decl in DECL.finditer(body):
            name=decl[1]
            if name not in called or name in ('UFUNCTION','UPROPERTY','GENERATED_BODY','return'):
                continue
            before=body[:decl.start(1)]
            if before.count('{')!=before.count('}') or re.search(r'\b(?:UFUNCTION|template)\b[^;{}]*$',before):
                continue
            # A body with an initializer list, or one whose parameters are only written differently, is not missing.
            body_of=re.compile(r'\b'+cls+r'(?:<[^<>]*>)?::'+name+r'\s*\((?:[^(){};]|\([^(){};]*\))*\)[^;(){}]*[{:]')
            if (name,signature(decl[2],decl[3],api.arguments)) not in defined and not any(body_of.search(t) for t in masked.values()):
                warn(header,base+decl.start(1),'LINK-MISSING',f'{cls}::{name} called locally without matching definition. Check the .cpp and linked modules.')
        for field in re.finditer(r'\b(?:(?:class\s+)?\w+\s*\*\s*|(?:bool|u?int(?:8|16|32|64)?|float|double)\s+)(\w+)\s*;',body):
            name=field[1]
            if body.count('{',0,field.start())!=body.count('}',0,field.start()):
                continue
            for file,m,code in methods:
                if m[2]==cls and parent is None and not re.search(r'\b'+name+r'\s*=',code):
                    warn(header,base+field.start(1),'INIT',f'{cls}::{name}: check member initialization in the constructor.')
                for func,fields in deletes.items():
                    if name in fields:
                        hit=re.search(r'\b'+func+r'\s*\([^;]*\)\s*;\s*(?:this->)?'+name+r'\s*->',code)
                        if hit:
                            warn(file,m.end()+hit.start(),'LIFETIME-CALL',f'{func} may delete {name} before dereference. Check control flow and ownership.')
        for file,m,code in methods:
            def emit(match,tag,msg):
                warn(file,m.end()+match.start(),tag,msg)
            for hit in re.finditer(r'\b(\w+)\.Add(?:Raw|Dynamic|UObject)\s*\(\s*this\b',code):
                if not re.search(r'\b'+hit[1]+r'\.Remove(?:All|Dynamic)?\s*\(',combined):
                    emit(hit,'DELEGATE',f'{hit[1]}: verify binding lifetime and teardown.')
            for hit in re.finditer(r'\bSetTimer\s*\(\s*(\w+)\s*,[^;]*?,\s*true\b',code):
                if not re.search(r'ClearTimer\s*\(\s*'+hit[1]+r'\b|ClearAllTimersForObject\s*\(\s*this',combined):
                    emit(hit,'TIMER',f'{hit[1]}: check when this repeating timer stops.')
            for hit in re.finditer(r'\bAsync(?:Task)?\s*\(\s*(?:EAsyncExecution::(?:ThreadPool|Thread)|ENamedThreads::Any\w+)[^;]*?\{',code):
                work=api.block(code,hit.end()-1)
                if re.search(r'\b(?:CreateWidget|SpawnActor|SetActorLocation|AddToViewport|DestroyComponent)\b',work):
                    emit(hit,'THREAD','Check game-thread affinity inside worker callback.')
            for hit in re.finditer(r'\b(\w+)\s*=\s*CreateWidget[^;]*;\s*\1->',code):
                emit(hit,'WIDGET',f'Check {hit[1]} before using the created widget.')
            for hit in re.finditer(r'\b(?:uint8|int8)\s+\w+\s*=\s*(-?\d+)\s*;',code):
                low,high=(0,255) if hit[0].startswith('u') else (-128,127)
                if len(hit[1])>10 or not low<=int(hit[1])<=high:
                    emit(hit,'NARROW','Literal is outside the destination integer range.')
            for hit in re.finditer(r'\b(\w+)\s*=\s*(?:GetOwner|GetController|GetPawn)\s*\(\s*\)\s*;\s*\1->',code):
                emit(hit,'OWNER',f'Check whether {hit[1]} is available during spawn or ownership changes.')
        rpcs={x[4]:x[1] for x in api.FUNCTION.finditer(body)}
        for file,m,code in methods:
            attrs=rpcs.get(m[2].removesuffix('_Implementation'),'')
            if 'NetMulticast' in attrs and re.search(r'\b\w+\s*=(?!=)',code):
                warn(file,m.start(),'LATE-JOIN','Multicast changes may be missed by late joiners. Check replicated persistent state.')
            if 'Client' in attrs:
                for rpc,spec in rpcs.items():
                    if 'NetMulticast' in spec and re.search(r'\b'+rpc+r'\s*\(',code):
                        warn(file,m.start(),'RPC-OWNER',f'Client-side {rpc} does not broadcast to other clients. Verify server routing.')
        for prop in api.PROPERTY.finditer(body):
            if 'Replicated' in prop[1] and re.search(r'TArray|TMap|FString|TSet',prop[2]):
                warn(header,base+prop.start(),'NET-SIZE',f'{prop[3]}: variable-size replication. Review update frequency, limits and relevance.')
