const {test}=require('node:test');const assert=require('node:assert/strict');
const {read,schemaCases,runSchemaCases}=require('../tools/check-contracts.cjs');
const {checkConfig,assess,checkDeclaredReport,inspectEvidence}=require('../tools/contract-policy.cjs');
const {sample,mutations}=require('./policy-fixtures.cjs');
test('published JSON schemas reject unsafe and malformed documents',()=>{assert.equal(runSchemaCases(schemaCases()).length,20)});
test('complete internally consistent fabricated evidence satisfies reference policy',()=>{const{b,c,m}=sample();assert.deepEqual(checkConfig(c),[]);assert.deepEqual(inspectEvidence(b,c,m),[]);assert.equal(assess(b,c,m).outcome,'VERIFIED_PATCH')});

for(const[name,mutate,expected]of mutations)test(name,()=>{const s=sample();mutate(s);assert.equal(assess(s.b,s.c,s.m).outcome,expected)});
test('unchanged original is reported without a repair claim',()=>{const{b,c,m}=sample();b.candidate=null;b.approval=null;b.checks=b.checks.filter(x=>x.phase!=='new_candidate');for(const x of b.checks){x.status='passed';x.exit_code=0;x.counts.passed=x.counts.collected;x.counts.failed=0}assert.equal(assess(b,c,m).outcome,'NO_CHANGE_OBSERVED')});
test('model-provided success declaration is not authoritative',()=>{const{b,c,m}=sample();b.checks=[];assert.ok(checkDeclaredReport(b,c,m).includes('DECLARED_OUTCOME_MISMATCH'))});
test('report explanations cannot substitute a different result reason',()=>{const{b,c,m}=sample();b.report.reason_codes=['MODEL_SAID_SUCCESS'];assert.deepEqual(checkDeclaredReport(b,c,m),['DECLARED_REASONS_MISMATCH'])});
test('repair cannot silently widen editable scope',()=>{const{c}=sample();c.repair.editable_roots=['src'];assert.ok(checkConfig(c).length===0);c.repair.protected_roots.push('src/integrations/invoices/tests');assert.ok(checkConfig(c).includes('EDIT_PROTECTED_OVERLAP'))});
test('model egress requires explicit configuration consent',()=>{const{c}=sample();c.model.source_egress='disabled';assert.ok(checkConfig(c).includes('MODEL_EGRESS_NOT_APPROVED'))});
test('shell invocation is rejected even with absolute executable',()=>{const{c}=sample();c.verification.checks[0].command=['/bin/bash','-c','echo success'];assert.ok(checkConfig(c).includes('SHELL_COMMAND_FORBIDDEN'))});
test('behavioral evaluation cannot be omitted',()=>{const{c}=sample();c.verification.checks=c.verification.checks.filter(x=>x.kind!=='behavior');assert.ok(checkConfig(c).includes('BEHAVIOR_CHECK_REQUIRED'))});
