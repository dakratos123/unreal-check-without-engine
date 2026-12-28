"""Full checks, API lookup, handoff, safe history and watch mode."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time
import uuid

import check_suite as suite
import engine_tools
import log_summary
import recovery
import ue_api
import ue_review as review


def notify(text):
    if sys.platform=='win32' and shutil.which('powershell.exe'):
        script="""Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$n = New-Object System.Windows.Forms.NotifyIcon
$n.Icon = [Drawing.SystemIcons]::Information
$n.Visible = $true
$n.ShowBalloonTip(3000, 'Unreal Check', $env:UE_CHECK_STATUS, 'Info')
Start-Sleep -Seconds 4
$n.Dispose()"""
        subprocess.Popen(['powershell.exe','-NoProfile','-NonInteractive','-Command',script],
                         env=dict(os.environ,UE_CHECK_STATUS=text),creationflags=subprocess.CREATE_NO_WINDOW)
    elif shutil.which('notify-send'):
        subprocess.Popen(['notify-send','Unreal Check',text])
    else:
        print('\a'+text,flush=True)


def stamps(root):
    return {f.relative_to(root).as_posix():(f.stat().st_size,f.stat().st_mtime_ns) for f in recovery.paths(root)}


def cycle(project,before=None,engine=None,db=None,checkpoint=False):
    root=review.root_of(project)
    result=suite.full(project,api_db=db)
    new,resolved=review.compare(result,before) if before else ([],0)
    dest=review.state_dir(root)/'watch'/uuid.uuid4().hex
    suite.export_ai(root,dest,result,before)
    info=dict(errors=result['errors'],warnings=result['warnings'],new=len(new),resolved=resolved,handoff=str(dest))
    if checkpoint and not result['errors']:
        info['gitRef']=recovery.git_checkpoint(root)
    if engine and not result['errors']:
        info['build']=engine_tools.build(project,engine)
    return result,info


def watch(project,engine=None,db=None,alerts=False,once=False,checkpoint=False):
    root=review.root_of(project)
    baseline=previous=None
    while True:
        current=stamps(root)
        if current!=previous:
            if not once:
                time.sleep(.5)
                if current!=stamps(root):
                    continue
            before=baseline
            baseline,status=cycle(project,before,engine,db,checkpoint)
            previous=current
            print(json.dumps(status,ensure_ascii=False),flush=True)
            if alerts:
                msg='{errors} errors, {warnings} warnings, +{new} / -{resolved}'.format(**status)
                if 'build' in status:
                    msg+=f" · build exit {status['build']['exit']}"
                notify(msg)
        if once:
            return int(bool(baseline['errors'] or status.get('build',{}).get('exit')))
        time.sleep(2)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='task',required=True)
    for task in ('mcp-config','full','doctor','handoff','watch','snapshot','timeline','compare','restore','checkpoint','clean'):
        cmd=sub.add_parser(task)
        cmd.add_argument('project',type=Path)
        if task in ('full','handoff','watch','mcp-config'):
            cmd.add_argument('--api-db',type=Path)
        if task=='full':
            cmd.add_argument('--json',action='store_true')
            cmd.add_argument('--ast',action='store_true')
            cmd.add_argument('--ue',default='auto')
        if task=='handoff':
            cmd.add_argument('folder',type=Path)
            cmd.add_argument('--baseline',type=Path)
        if task=='watch':
            cmd.add_argument('--git-checkpoint',action='store_true',help='create a local Git ref on each error-free scan')
            cmd.add_argument('--notify',action='store_true')
            cmd.add_argument('--once',action='store_true')
            cmd.add_argument('--build-with',type=Path,help='run trusted builds on every error-free scan')
        if task in ('restore','compare'):
            cmd.add_argument('snapshot')
        if task=='restore':
            cmd.add_argument('--file')
            cmd.add_argument('--apply',action='store_true')
        if task=='compare':
            cmd.add_argument('second',nargs='?')
        if task=='clean':
            cmd.add_argument('--move',action='append',default=[])
    cmd=sub.add_parser('resolve')
    cmd.add_argument('log',type=Path)
    cmd=sub.add_parser('index')
    cmd.add_argument('engine',type=Path)
    cmd.add_argument('database',type=Path)
    cmd=sub.add_parser('lookup')
    cmd.add_argument('database',type=Path)
    cmd.add_argument('symbol')
    a=parser.parse_args()
    task=a.task
    if hasattr(a,'project'):
        if not a.project.exists() or (a.project.is_file() and a.project.suffix not in ('.uproject','.uplugin')):
            raise ValueError('Select a folder, .uproject or .uplugin')
        root=review.root_of(a.project)
    if task=='mcp-config':
        args=[str(Path(__file__).resolve().with_name('ue_mcp.py')),str(a.project.resolve())]
        if a.api_db:
            args.extend(['--api-db',str(a.api_db.resolve(strict=True))])
        print(json.dumps({'mcpServers':{'unreal-check':{'command':sys.executable,'args':args}}},indent=2))
        return 0
    if task=='full':
        report=suite.full(a.project,a.ue,ast=a.ast,api_db=a.api_db)
        print(json.dumps(report,indent=2) if a.json else suite.summary(report)+'\n'+suite.uc.render(report))
        return int(report['errors']>0)
    if task=='watch':
        return watch(a.project,a.build_with,a.api_db,a.notify,a.once,a.git_checkpoint)
    if task=='handoff':
        previous=json.loads(a.baseline.read_text(encoding='utf-8-sig')) if a.baseline else None
        result=suite.export_ai(root,a.folder,suite.full(a.project,api_db=a.api_db),previous)
    elif task=='doctor':
        result=suite.doctor(root)
    elif task=='resolve':
        result=suite.resolve(log_summary.read(a.log))
    elif task=='index':
        result=ue_api.create(a.engine,a.database)
    elif task=='lookup':
        result=ue_api.lookup(a.database,a.symbol)
    elif task=='snapshot':
        result=recovery.snapshot(root)
    elif task=='timeline':
        result=recovery.timeline(root)
    elif task=='compare':
        result=recovery.compare(root,a.snapshot,a.second)
    elif task=='restore':
        rows=recovery.plan(root,a.snapshot,a.file)
        result=[name for name,_,_ in rows]
        print('Restore paths:',result)
        if rows and a.apply and input('Apply these replacements? [yes/no] ')=='yes':
            result={'previousSnapshot':recovery.restore(root,rows)}
    elif task=='checkpoint':
        result=recovery.git_checkpoint(root)
    elif task=='clean':
        result=recovery.cleanup_preview(root)
        if a.move:
            print({k:result[k] for k in a.move})
            if input('Close the editor and build tools. Move these folders to quarantine? [yes/no] ')=='yes':
                result=str(recovery.quarantine(root,a.move))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0


if __name__=='__main__':
    try:
        if hasattr(sys.stdout,'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8')
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,sqlite3.Error,EOFError) as exc:
        print(f'Incomplete: {exc}',file=sys.stderr)
        sys.exit(2)
