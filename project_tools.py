"""Advanced offline tools. Run python project_tools.py --help."""
import argparse
import json
from pathlib import Path
import sys
import asset_checks
import engine_tools
import project_insights as pi
import ue_review as review
import unreal_check as uc


def network(bytes_per_update,hz,clients,seconds=1):
    if not (0<=bytes_per_update<=10**9 and 0<=hz<=10000 and 0<=clients<=100000 and 0<seconds<=86400):
        raise ValueError('Enter realistic non-negative payload, rate and receiver count')
    rate=bytes_per_update*hz*clients
    return {'outgoingBytesPerSecond':rate,'payloadMiB':round(rate*seconds/(1024**2),4),
            'excludes':'transport headers, compression, packet loss and relevance filtering'}


def export_packs(root,focus,budget,directory):
    folder=Path(directory)
    parts=pi.packs(root,pi.index(root),focus,budget)
    results=[]
    for i,part in enumerate(parts,1):
        if i==1:
            folder.mkdir(parents=True,exist_ok=False)
        dest=folder/f'context-{i:03}.md'
        with dest.open('x',encoding='utf-8',newline='\n') as stream:
            stream.write(part)
        results.append({'file':str(dest),'estimatedTokens':(len(part)+2)//3})
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    cmd=parser.add_subparsers(dest='task',required=True)
    for action in ('map','docs','impact','assets','pack','review','build','history'):
        p=cmd.add_parser(action)
        p.add_argument('project',type=Path)
        if action in ('map','docs','assets'):
            p.add_argument('--output',type=Path,required=True)
        if action=='impact':
            p.add_argument('kind',choices=['Modules','Files','Classes','Methods'])
            p.add_argument('node')
        if action=='pack':
            p.add_argument('node')
            p.add_argument('directory',type=Path)
            p.add_argument('--budget',type=int,default=4000)
        if action=='review':
            p.add_argument('target')
            p.add_argument('replacement',type=Path)
            p.add_argument('--apply',action='store_true',help='prompt before replacing an existing source file')
        if action=='build':
            p.add_argument('--engine',type=Path,required=True)
            p.add_argument('--target')
            p.add_argument('--run',action='store_true',help='execute trusted engine and game build scripts')
    cmd.add_parser('engines')
    p=cmd.add_parser('network')
    p.add_argument('payload',type=int)
    p.add_argument('hz',type=float)
    p.add_argument('clients',type=int)
    p.add_argument('--seconds',type=int,default=1)
    a=parser.parse_args()
    task=a.task
    if hasattr(a,'project'):
        if not a.project.exists():
            raise ValueError('Missing project')
        root=review.root_of(a.project)
    if task=='engines':
        result=list(map(str,engine_tools.installations()))
    elif task=='network':
        result=network(a.payload,a.hz,a.clients,a.seconds)
    elif task=='build':
        if not a.run:
            result=engine_tools.command(a.project,a.engine,a.target)
        else:
            result=engine_tools.build(a.project,a.engine,a.target)
            print(json.dumps(result,indent=2))
            return int(result['exit']!=0)
    elif task=='history':
        file=review.state_dir(root)/'builds/history.jsonl'
        result=[json.loads(line) for line in file.read_text(encoding='utf8').splitlines()] if file.exists() else []
    elif task=='review':
        plans,added=pi.candidate(root,a.target,a.replacement)
        print(review.preview(plans))
        print('New findings:',json.dumps(added,indent=2))
        if any(x['level']=='error' for x in added):
            return 1
        if a.apply and input('Apply this diff with a backup? [yes/no] ').strip()=='yes':
            print('Backup:',review.apply(root,plans))
        return 0
    elif task=='pack':
        result=export_packs(root,a.node,a.budget,a.directory)
    elif task=='impact':
        edges=pi.reverse(pi.index(root)['graphs'][a.kind])
        if a.node not in edges:
            raise ValueError('Unknown graph node')
        result=pi.reach(edges,a.node)
    else:
        if task=='assets':
            output=json.dumps(asset_checks.audit(root),indent=2)
        elif task=='map':
            output=pi.graph(pi.index(root))
        else:
            output=pi.markdown(pi.index(root),uc.scan(root))
        with a.output.open('x',encoding='utf-8') as stream:
            stream.write(output)
        print(a.output)
        return 0
    print(json.dumps(result,indent=2))
    return 0


if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,ValueError,RuntimeError,EOFError) as exc:
        print(f'Incomplete: {exc}',file=sys.stderr)
        sys.exit(2)
