// Executable Phase 1 reference semantics, not a production execution/verification engine.
// Call after JSON Schema validation. Never authenticate arbitrary bundles by this checker.
const contextsEqual=(a,b)=>a&&b&&Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>a[k]===b[k]);
const within=(p,root)=>p===root||p.startsWith(root+'/');
const fixedProtected=['tests','fixtures','contracts','.github','.git','schemas','tools'];
function checkConfig(c){
  const errors=[];
  for(const p of c.repair.editable_roots){
    if(!c.repository.source_roots.some(r=>within(p,r)))errors.push('EDIT_OUTSIDE_SOURCE');
    if([...fixedProtected,...c.repair.protected_roots].some(r=>within(p,r)||within(r,p)))errors.push('EDIT_PROTECTED_OVERLAP');
  }
  if(!c.verification.checks.some(v=>v.kind==='behavior'))errors.push('BEHAVIOR_CHECK_REQUIRED');
  const names=c.verification.checks.map(v=>v.id);
  if(new Set(names).size!==names.length)errors.push('DUPLICATE_CHECK_ID');
  if(!c.preparation.allow_network&&c.preparation.allowed_hosts.length)errors.push('PREPARATION_NETWORK_CONFLICT');
  if(c.preparation.allow_network&&!c.preparation.allowed_hosts.length)errors.push('PREPARATION_ALLOWLIST_REQUIRED');
  if(c.model.enabled&&c.model.source_egress!=='explicitly_approved')errors.push('MODEL_EGRESS_NOT_APPROVED');
  if(c.repair.enabled&&!c.model.enabled)errors.push('REPAIR_MODEL_REQUIRED');
  if(c.retention.raw_source_days>c.retention.run_days)errors.push('SOURCE_RETENTION_EXCEEDS_RUN');
  if(c.integration.old_contract===c.integration.new_contract)errors.push('CONTRACT_VERSIONS_SAME_PATH');
  for(const check of c.verification.checks){
    if(check.command.some(arg=>arg.includes('\n')||arg.includes('\r')||arg.includes('\0')))errors.push('COMMAND_CONTROL_CHARACTER');
    const executable=check.command[0].replace(/\\/g,'/').split('/').pop().toLowerCase();
    if(['sh','bash','cmd','cmd.exe','powershell','pwsh','powershell.exe','pwsh.exe'].includes(executable))errors.push('SHELL_COMMAND_FORBIDDEN');
  }
  return [...new Set(errors)];
}
function inspectEvidence(b,c,manifest){
  const errors=[];const ctx=b.run.context;
  if(!contextsEqual(b.snapshot.context,ctx))errors.push('SNAPSHOT_CONTEXT_MISMATCH');
  if(manifest.fixture_hash!==ctx.fixture_hash||manifest.fixture_id!==c.verification.fixture_id)errors.push('FIXTURE_MANIFEST_MISMATCH');
  const sets=new Map();
  for(const set of manifest.case_sets){if(sets.has(set.check_id))errors.push('DUPLICATE_MANIFEST_CHECK');sets.set(set.check_id,set.case_ids);}
  if(manifest.case_sets.length!==c.verification.checks.length||c.verification.checks.some(ch=>!sets.has(ch.id)))errors.push('MANIFEST_CHECK_SET_MISMATCH');
  for(const check of c.verification.checks)if((sets.get(check.id)?.length||0)<check.expected_min_cases)errors.push('FIXTURE_BELOW_MINIMUM_CASES');
  const checkIds=new Set(), pairs=new Set();
  for(const check of b.checks){
    if(checkIds.has(check.id))errors.push('DUPLICATE_RESULT_ID');checkIds.add(check.id);
    const pair=check.phase+':'+check.check_id;if(pairs.has(pair))errors.push('DUPLICATE_PHASE_CHECK');pairs.add(pair);
    if(check.run_id!==b.run.id||!contextsEqual(check.context,ctx))errors.push('CHECK_CONTEXT_MISMATCH');
    const source=check.phase==='new_candidate'?b.candidate?.sha256:ctx.source_hash;
    if(check.source_hash!==source)errors.push('CHECK_SOURCE_MISMATCH');
    const ids=sets.get(check.check_id);
    if(!ids)errors.push('UNREGISTERED_CHECK');
    else if(JSON.stringify([...check.expected_case_ids].sort())!==JSON.stringify([...ids].sort()))errors.push('EXPECTED_CASE_SET_MISMATCH');
    if(check.observed_case_ids.some(v=>!ids?.includes(v)))errors.push('UNEXPECTED_CASE_ID');
    if(check.counts.collected!==check.observed_case_ids.length)errors.push('OBSERVED_CASE_COUNT_MISMATCH');
    if(check.counts.collected!==check.counts.passed+check.counts.failed+check.counts.skipped)errors.push('CASE_COUNTS_INCONSISTENT');
    if(check.status==='passed'&&(check.exit_code!==0||check.counts.failed||check.counts.skipped||!check.counts.collected))errors.push('FALSE_PASSED_STATUS');
    if(check.status==='failed'&&(!check.counts.failed||check.exit_code===0||check.exit_code===null))errors.push('FAILURE_NOT_ATTRIBUTED_TO_CASE');
  }
  if(b.candidate){
    if(b.candidate.run_id!==b.run.id||b.candidate.base_source_hash!==ctx.source_hash||!contextsEqual(b.candidate.context,ctx))errors.push('CANDIDATE_CONTEXT_MISMATCH');
    for(const file of b.candidate.changed_files){
      if(!c.repair.editable_roots.some(r=>within(file,r))||[...fixedProtected,...c.repair.protected_roots].some(r=>within(file,r)))errors.push('CANDIDATE_PATH_FORBIDDEN');
      if(!file.endsWith('.py')||file.split('/').some(part=>fixedProtected.includes(part))||!b.snapshot.files.some(v=>v.path===file))errors.push('CANDIDATE_FILE_UNSUPPORTED');
    }
  }
  if(b.approval&&(!b.candidate||b.approval.candidate_hash!==b.candidate.sha256||!contextsEqual(b.approval.context,ctx)))errors.push('STALE_APPROVAL');
  const changes=new Set(b.changes.map(v=>v.id));
  if(changes.size!==b.changes.length)errors.push('DUPLICATE_CHANGE_ID');
  for(const change of b.changes)if(change.mapping==='confirmed'&&!change.guidance_reference)errors.push('CONFIRMATION_WITHOUT_PROVENANCE');
  for(const usage of b.usages){if(!changes.has(usage.change_id))errors.push('USAGE_UNKNOWN_CHANGE');if(usage.start_line>usage.end_line)errors.push('USAGE_LINE_ORDER');if(!b.snapshot.files.some(v=>v.path===usage.path))errors.push('USAGE_UNKNOWN_FILE');}
  let sequence=0;
  for(const event of b.events){if(event.run_id!==b.run.id||event.sequence<=sequence)errors.push('EVENT_ORDER_OR_RUN');sequence=event.sequence;}
  if(!Number.isFinite(Date.parse(b.run.created_at))||!Number.isFinite(Date.parse(b.run.updated_at)))errors.push('TIMESTAMP_INVALID');
  if(Date.parse(b.run.updated_at)<Date.parse(b.run.created_at))errors.push('TIMESTAMP_ORDER');
  return [...new Set(errors)];
}
function assess(b,c,manifest){
  const invalid=[...checkConfig(c),...inspectEvidence(b,c,manifest)];
  const result=(outcome,reason_codes)=>({outcome,reason_codes});
  if(invalid.length)return result('VERIFICATION_INCOMPLETE',[...new Set(invalid)]);
  if(b.run.evidence_origin!=='executed')return result('VERIFICATION_INCOMPLETE',['ILLUSTRATIVE_EVIDENCE']);
  if(b.run.stage!=='completed')return result('VERIFICATION_INCOMPLETE',['RUN_NOT_COMPLETED']);
  if(b.run.stop_reason==='user_cancel')return result('CANCELLED',['USER_CANCELLED']);
  if(b.run.stop_reason==='provider_error')return result('PROVIDER_ERROR',['MODEL_PROVIDER_FAILED']);
  if(b.run.stop_reason==='unsupported_input'||b.run.coverage==='unsupported')return result('UNSUPPORTED',['UNSUPPORTED_SCOPE']);
  if(b.changes.some(change=>change.kind==='unsupported_change'))return result('NEEDS_REVIEW',['UNSUPPORTED_CHANGE_REQUIRES_TRIAGE']);
  function phase(name){
    const checks=c.verification.checks.map(v=>b.checks.find(t=>t.phase===name&&t.check_id===v.id));
    const complete=checks.every((r,i)=>r&&r.fixture_ready&&['passed','failed'].includes(r.status)&&r.counts.collected>=c.verification.checks[i].expected_min_cases&&r.counts.skipped===0&&r.observed_case_ids.length===setsFor(r.check_id).length&&setsFor(r.check_id).every(id=>r.observed_case_ids.includes(id)));
    return {complete,passed:complete&&checks.every(r=>r.status==='passed'),failed:complete&&checks.some(r=>r.status==='failed')};
  }
  const setsFor=id=>manifest.case_sets.find(s=>s.check_id===id)?.case_ids||[];
  const old=phase('old_baseline');if(!old.complete)return result('VERIFICATION_INCOMPLETE',['OLD_BASELINE_INCOMPLETE']);
  if(!old.passed)return result('BASELINE_INVALID',['OLD_BASELINE_FAILED']);
  if(b.run.coverage==='unresolved_affected_usage'||b.run.unresolved_mapping_ids.length||b.changes.some(v=>v.mapping==='proposed')||b.usages.some(v=>v.status!=='confirmed'))return result('NEEDS_REVIEW',['UNRESOLVED_IMPACT_OR_MAPPING']);
  const original=phase('new_original');if(!original.complete)return result('VERIFICATION_INCOMPLETE',['NEW_ORIGINAL_INCOMPLETE']);
  if(!b.candidate){return original.passed?result('NO_CHANGE_OBSERVED',['DECLARED_CASES_UNCHANGED']):result('PATCH_FAILED',['NO_CANDIDATE_FOR_OBSERVED_REGRESSION']);}
  if(!c.repair.enabled)return result('NEEDS_REVIEW',['REPAIR_DISABLED']);
  if(b.candidate.policy_status!=='accepted'||!b.candidate.changed_files.length||b.candidate.sha256===ctxHash(b))return result('PATCH_FAILED',['EMPTY_OR_REJECTED_PATCH']);
  if(!b.approval)return result('NEEDS_REVIEW',['APPROVAL_REQUIRED']);
  if(original.passed)return result('NEEDS_REVIEW',['PATCH_WITHOUT_OBSERVED_REGRESSION']);
  const candidate=phase('new_candidate');if(!candidate.complete)return result('VERIFICATION_INCOMPLETE',['CANDIDATE_CHECKS_INCOMPLETE']);
  if(!candidate.passed)return result('PATCH_FAILED',['CANDIDATE_BEHAVIOR_FAILED']);
  return result('VERIFIED_PATCH',['DECLARED_BEHAVIOR_CHECKS_PASSED']);
}
const ctxHash=b=>b.run.context.source_hash;
function checkDeclaredReport(b,c,m){
  const expected=assess(b,c,m),errors=[];
  if(b.report.outcome!==expected.outcome)errors.push('DECLARED_OUTCOME_MISMATCH');
  if(JSON.stringify([...b.report.reason_codes].sort())!==JSON.stringify([...expected.reason_codes].sort()))errors.push('DECLARED_REASONS_MISMATCH');
  return errors;
}
module.exports={checkConfig,inspectEvidence,assess,checkDeclaredReport,contextsEqual};
