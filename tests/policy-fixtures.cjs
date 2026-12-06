const {read}=require('../tools/check-contracts.cjs');
function sample(){
  const c=read('examples/project.json'),b=read('examples/evidence-bundle.json'),m=read('examples/fixture-manifest.json');
  c.model.enabled=true;c.model.source_egress='explicitly_approved';c.repair.enabled=true;
  b.run.evidence_origin='executed'; // Fabricated unit-test data; never written as live execution evidence.
  const ctx=b.run.context;const candidateHash='3'.repeat(64);
  b.candidate={id:'candidate-one',run_id:b.run.id,sha256:candidateHash,base_source_hash:ctx.source_hash,context:structuredClone(ctx),changed_files:['src/integrations/invoices/client.py'],patch_sha256:'4'.repeat(64),policy_status:'accepted',approval_required:true};
  b.approval={candidate_hash:candidateHash,context:structuredClone(ctx),actor_id:'engineer-local',approved_at:'2026-12-04T15:00:00Z'};
  b.checks=[];
  for(const phase of ['old_baseline','new_original','new_candidate'])for(const set of m.case_sets){const failed=phase==='new_original'&&set.check_id==='invoice-behavior';b.checks.push({id:'result-'+b.checks.length,check_id:set.check_id,run_id:b.run.id,phase,source_hash:phase==='new_candidate'?candidateHash:ctx.source_hash,context:structuredClone(ctx),status:failed?'failed':'passed',counts:{collected:set.case_ids.length,passed:set.case_ids.length-(failed?1:0),failed:failed?1:0,skipped:0},exit_code:failed?1:0,duration_ms:5,log_sha256:'5'.repeat(64),expected_case_ids:[...set.case_ids],observed_case_ids:[...set.case_ids],fixture_ready:true});}
  b.report.outcome='VERIFIED_PATCH';b.report.reason_codes=['DECLARED_BEHAVIOR_CHECKS_PASSED'];return{b,c,m};
}
const mutations=[
  ['illustrative evidence cannot verify',s=>s.b.run.evidence_origin='illustrative','VERIFICATION_INCOMPLETE'],
  ['missing behavioral check',s=>s.b.checks=s.b.checks.filter(x=>!(x.phase==='new_candidate'&&x.check_id==='invoice-behavior')),'VERIFICATION_INCOMPLETE'],
  ['stale candidate approval',s=>s.b.approval.candidate_hash='6'.repeat(64),'VERIFICATION_INCOMPLETE'],
  ['changed environment invalidates approval',s=>s.b.approval.context.environment_hash='6'.repeat(64),'VERIFICATION_INCOMPLETE'],
  ['check from another run',s=>s.b.checks[0].run_id='run-other','VERIFICATION_INCOMPLETE'],
  ['duplicate check cannot replace missing coverage',s=>s.b.checks.push(structuredClone(s.b.checks[0])),'VERIFICATION_INCOMPLETE'],
  ['wrong source was checked',s=>s.b.checks.at(-1).source_hash=s.b.run.context.source_hash,'VERIFICATION_INCOMPLETE'],
  ['skipped candidate cases',s=>{const x=s.b.checks.at(-1);x.status='skipped';x.counts={collected:3,passed:0,failed:0,skipped:3};x.exit_code=null},'VERIFICATION_INCOMPLETE'],
  ['candidate timeout',s=>{s.b.checks.at(-1).status='timed_out';s.b.checks.at(-1).exit_code=null},'VERIFICATION_INCOMPLETE'],
  ['empty test collection',s=>{const x=s.b.checks.at(-1);x.counts={collected:0,passed:0,failed:0,skipped:0};x.observed_case_ids=[]},'VERIFICATION_INCOMPLETE'],
  ['partial candidate failure',s=>{const x=s.b.checks.at(-1);x.status='failed';x.exit_code=1;x.counts.passed--;x.counts.failed++},'PATCH_FAILED'],
  ['failing old baseline',s=>{const x=s.b.checks[0];x.status='failed';x.exit_code=1;x.counts.passed--;x.counts.failed++},'BASELINE_INVALID'],
  ['unresolved mapping',s=>s.b.run.unresolved_mapping_ids=['change-name'],'NEEDS_REVIEW'],
  ['unresolved affected usage',s=>s.b.run.coverage='unresolved_affected_usage','NEEDS_REVIEW'],
  ['unconfirmed candidate usage',s=>s.b.usages[0].status='candidate','NEEDS_REVIEW'],
  ['unsupported input',s=>s.b.run.stop_reason='unsupported_input','UNSUPPORTED'],
  ['user cancellation',s=>s.b.run.stop_reason='user_cancel','CANCELLED'],
  ['provider error',s=>s.b.run.stop_reason='provider_error','PROVIDER_ERROR'],
  ['empty repair',s=>s.b.candidate.changed_files=[],'PATCH_FAILED'],
  ['candidate identical to original',s=>{s.b.candidate.sha256=s.b.run.context.source_hash;s.b.approval.candidate_hash=s.b.candidate.sha256;for(const x of s.b.checks.filter(x=>x.phase==='new_candidate'))x.source_hash=s.b.candidate.sha256},'PATCH_FAILED'],
  ['protected test mutation',s=>s.b.candidate.changed_files=['tests/test_client.py'],'VERIFICATION_INCOMPLETE'],
  ['new unreviewed file',s=>s.b.candidate.changed_files=['src/integrations/invoices/new.py'],'VERIFICATION_INCOMPLETE'],
  ['missing approval',s=>s.b.approval=null,'NEEDS_REVIEW'],
  ['no candidate for regression',s=>{s.b.candidate=null;s.b.approval=null;s.b.checks=s.b.checks.filter(x=>x.phase!=='new_candidate')},'PATCH_FAILED'],
  ['incomplete lifecycle',s=>s.b.run.stage='verifying','VERIFICATION_INCOMPLETE'],
  ['expected case substituted',s=>s.b.checks.at(-1).expected_case_ids=['different-case'],'VERIFICATION_INCOMPLETE'],
  ['server not ready',s=>s.b.checks.at(-1).fixture_ready=false,'VERIFICATION_INCOMPLETE'],
  ['counts disagree',s=>s.b.checks.at(-1).counts.passed++,'VERIFICATION_INCOMPLETE']
];
module.exports={sample,mutations};
