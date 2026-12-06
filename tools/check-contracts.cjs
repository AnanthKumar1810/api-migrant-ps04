const fs=require('node:fs');
const path=require('node:path');
const os=require('node:os');
const {spawnSync}=require('node:child_process');
const {checkConfig,checkDeclaredReport}=require('./contract-policy.cjs');
const root=path.resolve(__dirname,'..');
const read=name=>JSON.parse(fs.readFileSync(path.join(root,name),'utf8'));
function schemaCases(){
  const config=read('examples/project.json'),bundle=read('examples/evidence-bundle.json'),proposal=read('examples/proposal.json'),manifest=read('examples/fixture-manifest.json');
  const cases=[];
  function add(name,schema,instance,expected){cases.push({name,schema:path.join(root,'schemas',schema+'.schema.json'),instance,expected});}
  function negative(name,schema,value,mutate){const copy=structuredClone(value);mutate(copy);add(name,schema,copy,false);}
  add('valid local configuration','project',config,true);
  add('valid illustrative evidence','evidence-bundle',bundle,true);
  add('valid bounded proposal','proposal',proposal,true);
  add('valid fixture manifest','fixture-manifest',manifest,true);
  negative('unknown configuration setting','project',config,v=>v.execution.ignore_errors=true);
  negative('string false is not boolean false','project',config,v=>v.model.enabled='false');
  negative('network cannot become unrestricted','project',config,v=>v.execution.network='internet');
  negative('baseline cannot be disabled','project',config,v=>v.verification.baseline_required=false);
  negative('required check cannot become optional','project',config,v=>v.verification.checks[0].required=false);
  negative('parent path escape','project',config,v=>v.repair.editable_roots=['src/../../outside']);
  negative('absolute Windows path','project',config,v=>v.integration.old_contract='C:/private/spec.json');
  negative('backslash path ambiguity','project',config,v=>v.integration.old_contract='contracts\\old.json');
  negative('blank executable list','project',config,v=>v.verification.checks[0].command=[]);
  negative('zero required case minimum','project',config,v=>v.verification.checks[0].expected_min_cases=0);
  negative('raw model credential field','project',config,v=>v.model.api_key='not-a-real-key');
  negative('unknown success outcome','evidence-bundle',bundle,v=>v.report.outcome='SUCCESS');
  negative('missing coverage statement','evidence-bundle',bundle,v=>delete v.run.coverage);
  negative('unknown proposed file operation','proposal',proposal,v=>v.edits[0].delete_file=true);
  negative('proposal parent traversal','proposal',proposal,v=>v.edits[0].path='../tests/test.py');
  negative('duplicate fixture cases','fixture-manifest',manifest,v=>v.case_sets[0].case_ids=['same-case','same-case']);
  return cases;
}
function runSchemaCases(cases){
  const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'api-migration-schema-'));
  try{
    const file=path.join(tmp,'cases.json');fs.writeFileSync(file,JSON.stringify(cases));
    const executable=process.platform==='win32'?(process.env.PHASE1_PWSH||'pwsh'):(process.env.PHASE2_PYTHON||'python3');
    const args=process.platform==='win32'?['-NoProfile','-NonInteractive','-File',path.join(root,'tools/validate-schemas.ps1'),'-CasesFile',file]:[path.join(root,'tools/validate-schemas.py'),file];
    const result=spawnSync(executable,args,{encoding:'utf8',timeout:60000,maxBuffer:1024*1024});
    if(result.error)throw result.error;
    if(result.status!==0)throw Error('Schema validator failed: '+result.stderr);
    const rows=JSON.parse(result.stdout.trim());
    const failures=rows.filter(r=>r.valid!==r.expected);
    if(failures.length)throw Error('Schema expectations failed: '+JSON.stringify(failures));
    return rows;
  }finally{fs.rmSync(tmp,{recursive:true,force:true});}
}
function checkDocs(){
  const required=['README.md','docs/PRODUCT.md','docs/SUPPORT.md','docs/ARCHITECTURE.md','docs/CONFIGURATION.md','docs/DATA_CONTRACTS.md','docs/SECURITY.md','docs/ACCEPTANCE.md','docs/DECISIONS.md','docs/LEARNING_GUIDE.md','docs/SOURCES.md','docs/PHASE_2_HANDOFF.md','docs/PHASE_1_REVIEW.md'];
  for(const name of required)if(!fs.existsSync(path.join(root,name)))throw Error('Missing document '+name);
  for(const name of required){const content=fs.readFileSync(path.join(root,name),'utf8');for(const m of content.matchAll(/\]\(([^)]+)\)/g)){const target=m[1];if(!/^(https?:|#)/.test(target)&&!fs.existsSync(path.resolve(path.dirname(path.join(root,name)),target.split('#')[0])))throw Error('Broken link in '+name+': '+target);}}
  return required.length;
}
if(require.main===module){
  const rows=runSchemaCases(schemaCases());
  const config=read('examples/project.json'),bundle=read('examples/evidence-bundle.json'),manifest=read('examples/fixture-manifest.json');
  const errors=[...checkConfig(config),...checkDeclaredReport(bundle,config,manifest)];
  if(errors.length)throw Error(errors.join(', '));
  console.log(JSON.stringify({schema_cases:rows.length,schema_cases_passed:rows.length,documents_checked:checkDocs(),illustrative_bundle_outcome:bundle.report.outcome,production_execution_performed:false},null,2));
}
module.exports={schemaCases,runSchemaCases,read,checkDocs};
