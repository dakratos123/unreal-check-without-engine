const assert=require('node:assert/strict');
const path=require('node:path');
const Module=require('node:module');
const load=Module._load;
Module._load=function(name,...args){
  if(name==='vscode')return {DiagnosticSeverity:{Error:0,Warning:1},Diagnostic:class{constructor(range,message,severity){Object.assign(this,{range,message,severity})}},Range:class{constructor(line){this.line=line}},Uri:{file:f=>f}};
  return load.call(this,name,...args);
};
const {diagnostics}=require('../integrations/vscode/extension');
Module._load=load;
const root=path.resolve('tests/Broken');
const report=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
report.findings.push({level:'error',location:'../outside.h:4',message:'bad'});
const result=diagnostics(report,root);
assert.ok(result.every(([f])=>f.startsWith(root+path.sep)));
assert.ok(result.some(([f,list])=>f.endsWith('Lamp.h') && list.some(d=>d.range.line===10 && d.severity===0)));
