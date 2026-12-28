'use strict';
const vscode = require('vscode');
const path = require('node:path');
const {execFile} = require('node:child_process');

function diagnostics(data, root) {
  const files = new Map();
  for (const row of data.findings) {
    const m = /^(.*):(\d+)$/.exec(row.location);
    if (!m) continue;
    const file = path.resolve(root,m[1]);
    const rel = path.relative(root,file);
    if (rel.startsWith('..'+path.sep) || path.isAbsolute(rel)) continue;
    const line = Math.max(0,Number(m[2])-1);
    const severity = row.level==='error' ? vscode.DiagnosticSeverity.Error : vscode.DiagnosticSeverity.Warning;
    const diag = new vscode.Diagnostic(new vscode.Range(line,0,line,1),row.message,severity);
    diag.source='Unreal Check';
    if (!files.has(file)) files.set(file,[]);
    files.get(file).push(diag);
  }
  return [...files].map(([file,rows])=>[vscode.Uri.file(file),rows]);
}

function activate(context) {
  const collection=vscode.languages.createDiagnosticCollection('unrealCheck');
  let child,timer;
  const scan=(uri)=>{
    if (!vscode.workspace.isTrusted) return;
    const current=uri || vscode.window.activeTextEditor?.document.uri;
    const folder=(current && vscode.workspace.getWorkspaceFolder(current)) || vscode.workspace.workspaceFolders?.[0];
    if (!folder || folder.uri.scheme!=='file') return vscode.window.showErrorMessage('Open a local game folder.');
    const config=vscode.workspace.getConfiguration('unrealCheck');
    const python=config.get('python') || (process.platform==='win32'?'python':'python3');
    const script=context.asAbsolutePath('checker/unreal_check.py');
    if (child) child.kill();
    const root=folder.uri.fsPath;
    const proc=execFile(python,['-E','-s',script,root,'--format','json'],
      {timeout:120000,maxBuffer:16*1024*1024,windowsHide:true,cwd:path.dirname(script)},(err,out,stderr)=>{
        if (child!==proc) return;
        child=null;
        collection.clear();
        try {
          if (err && err.code!==1) throw Error(stderr||err.message);
          const data=JSON.parse(out);
          collection.set(diagnostics(data,root));
          vscode.window.setStatusBarMessage('Unreal Check · '+data.errors+' errors · '+data.warnings+' warnings',5000);
        } catch(e) { vscode.window.showErrorMessage('Unreal Check: '+e.message.slice(0,500)); }
      });
    child=proc;
  };
  context.subscriptions.push(collection,vscode.commands.registerCommand('unrealCheck.scan',()=>scan()),
    vscode.workspace.onDidSaveTextDocument(doc=>{
      if (!/\.(cpp|h|hpp|inl)$/.test(doc.fileName) || !vscode.workspace.getConfiguration('unrealCheck').get('onSave')) return;
      clearTimeout(timer);
      timer=setTimeout(()=>scan(doc.uri),600);
    }),
    {dispose:()=>{clearTimeout(timer);const last=child;child=null;if(last)last.kill();}});
}
module.exports={activate,diagnostics};
