"""Portable planning and verifier-policy tests; never execute consumer code."""
import ast
import copy
import json
import shutil
import sys
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from api_migration.analysis import analyze
from api_migration.approvals import MappingApproval
from api_migration.jsonio import ContractError, digest, canonical
from api_migration.planning import key_edit, make_plan
from api_migration.candidates import build_candidate, inspect_candidate, approve_candidate, require_candidate_approval
from api_migration.migration_files import inventory, identity
from api_migration.rename_fixture import behavior_cases, compare_observations
from api_migration.verification import verify_candidate, verify_migration_export, assess_verification, unit_observations, UNIT_IDS


class PlanningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.repo = self.base/'repo'
        shutil.copytree(ROOT/'examples/request-rename-repo',self.repo)
        analyze(self.repo,self.base/'analysis')
        self.raw = (self.base/'analysis/analysis.json').read_bytes()
        self.report = json.loads(self.raw)
        self.mapping = self.report['mapping_candidates'][0]
        self.usage = next(u for u in self.report['usages'] if u['kind']=='request_field')
        self.approval = MappingApproval(digest(self.raw),self.mapping['id'],self.usage['id'])

    def build(self):
        bundle = self.base/'bundle'
        build_candidate(self.repo,self.raw,self.approval,bundle)
        return bundle

    def changed_report(self):
        raw = canonical(self.report)
        return raw,MappingApproval(digest(raw),self.approval.mapping_id,self.approval.usage_id)

    def test_plan_is_deterministic(self):
        self.assertEqual(make_plan(self.repo,self.raw,self.approval),make_plan(self.repo,self.raw,self.approval))

    def test_only_approved_key_changes_original_preserved(self):
        before = inventory(self.repo)
        bundle = self.build()
        after = inventory(bundle/'candidate')
        self.assertEqual(before,inventory(self.repo))
        self.assertEqual([p for p in before if before[p]!=after[p]],['src/payloads.py'])
        self.assertEqual(after['src/payloads.py'].count(b'customer_name'),1)
        self.assertEqual(after['src/payloads.py'].count(b'customer_display_name'),1)
        self.assertEqual(inspect_candidate(bundle)['changed_files'],['src/payloads.py'])

    def test_stale_source_is_rejected(self):
        path = self.repo/'src/payloads.py';path.write_bytes(path.read_bytes()+b'\n# changed\n')
        with self.assertRaisesRegex(ContractError,'inputs differ'):
            make_plan(self.repo,self.raw,self.approval)

    def test_new_source_is_rejected(self):
        (self.repo/'src/extra.py').write_text('x=1\n')
        with self.assertRaisesRegex(ContractError,'inputs differ'):
            make_plan(self.repo,self.raw,self.approval)

    def test_ambiguous_mapping_is_rejected(self):
        self.mapping['ambiguous']=True;raw,approval=self.changed_report()
        with self.assertRaisesRegex(ContractError,'unambiguous'):
            make_plan(self.repo,raw,approval)

    def test_duplicate_mapping_is_rejected(self):
        self.report['mapping_candidates'].append(copy.deepcopy(self.mapping));raw,approval=self.changed_report()
        with self.assertRaisesRegex(ContractError,'exactly one mapping'):
            make_plan(self.repo,raw,approval)

    def test_missing_usage_is_rejected(self):
        self.report['usages']=[];raw,approval=self.changed_report()
        with self.assertRaisesRegex(ContractError,'exactly one usage'):
            make_plan(self.repo,raw,approval)

    def test_addition_only_usage_is_rejected(self):
        added = next(c for c in self.report['changes'] if c['kind']=='request_field_added')
        self.usage['change_ids']=[added['id']];raw,approval=self.changed_report()
        with self.assertRaisesRegex(ContractError,'removed field'):
            make_plan(self.repo,raw,approval)

    def test_other_change_remains_unresolved(self):
        extra=copy.deepcopy(self.report['changes'][0]);extra['id']='extra-change';self.report['changes'].append(extra)
        raw,approval=self.changed_report()
        with self.assertRaisesRegex(ContractError,'Other API changes'):
            make_plan(self.repo,raw,approval)

    def test_protected_editable_root_cannot_be_enabled(self):
        cfg=json.loads((self.repo/'api-migration.json').read_text());cfg['repair']['editable_roots']=['tests']
        (self.repo/'api-migration.json').write_text(json.dumps(cfg))
        with self.assertRaises(ContractError):make_plan(self.repo,self.raw,self.approval)

    def test_output_inside_repo_rejected(self):
        with self.assertRaisesRegex(ContractError,'Output must'):
            build_candidate(self.repo,self.raw,self.approval,self.repo/'candidate')

    def test_existing_output_rejected(self):
        bundle=self.build()
        with self.assertRaisesRegex(ContractError,'existing output'):
            build_candidate(self.repo,self.raw,self.approval,bundle)

    def test_candidate_extra_edit_rejected(self):
        bundle=self.build();(bundle/'candidate/src/client.py').write_text('raise RuntimeError()\n')
        with self.assertRaisesRegex(ContractError,'exact approved edit'):inspect_candidate(bundle)

    def test_candidate_missing_file_rejected(self):
        bundle=self.build();(bundle/'candidate/tests/test_client.py').unlink()
        with self.assertRaisesRegex(ContractError,'exact approved edit'):inspect_candidate(bundle)

    def test_modified_plan_rejected(self):
        bundle=self.build();p=json.loads((bundle/'plan.json').read_text());p['edit']['start_byte']+=1
        (bundle/'plan.json').write_text(json.dumps(p))
        with self.assertRaisesRegex(ContractError,'Plan does not match'):inspect_candidate(bundle)

    def test_displayed_diff_tampering_rejected(self):
        bundle=self.build();(bundle/'candidate.patch').write_text('harmless change\n')
        with self.assertRaisesRegex(ContractError,'Displayed diff'):approve_candidate(bundle,'reviewer')

    def test_approval_binds_candidate(self):
        bundle=self.build();context=inspect_candidate(bundle)
        with self.assertRaises(OSError):require_candidate_approval(bundle,context)
        approve_candidate(bundle,'local-reviewer')
        require_candidate_approval(bundle,context)
        context['candidate_tree_hash']='0'*64
        with self.assertRaisesRegex(ContractError,'stale candidate'):require_candidate_approval(bundle,context)

    def test_windows_refuses_consumer_execution(self):
        bundle=self.build();approve_candidate(bundle,'local-reviewer')
        with patch('api_migration.verification.platform.system',return_value='Windows'):
            report=verify_candidate(bundle,self.base/'verification')
        self.assertEqual(report['outcome'],'VERIFICATION_INCOMPLETE')
        self.assertFalse(report['verified']);self.assertEqual(report['checks'],[])
        verify_migration_export(self.base/'verification')
        (self.base/'verification/extra.txt').write_text('unindexed')
        with self.assertRaisesRegex(ContractError,'unindexed'):verify_migration_export(self.base/'verification')


class KeyTests(unittest.TestCase):
    def evidence(self,raw,key):
        tree=ast.parse(raw.decode('utf-8'));node=next(n for n in ast.walk(tree) if isinstance(n,ast.Dict))
        key=next(k for k in node.keys if isinstance(k,ast.Constant) and k.value==key)
        return {'path':'src/payloads.py','start_line':key.lineno,'end_line':key.end_lineno,'start_column':key.col_offset,'end_column':key.end_col_offset}

    def test_unicode_byte_offsets_and_crlf_preserved(self):
        raw='value = {"é": 1, "customer_name": "A"}\r\n'.encode('utf-8')
        edit=key_edit(raw,self.evidence(raw,'customer_name'),'customer_name','customer_display_name')
        from api_migration.candidates import apply_edit
        changed=apply_edit({'src/payloads.py':raw},edit)['src/payloads.py']
        self.assertEqual(changed,raw.replace(b'"customer_name"',b'"customer_display_name"'))
        self.assertTrue(changed.endswith(b'\r\n'))

    def test_key_collision_rejected(self):
        raw=b'x={"customer_name":1,"customer_display_name":2}\n'
        with self.assertRaisesRegex(ContractError,'colliding'):key_edit(raw,self.evidence(raw,'customer_name'),'customer_name','customer_display_name')

    def test_dict_expansion_rejected(self):
        raw=b'x={"customer_name":1,**other}\n'
        with self.assertRaisesRegex(ContractError,'expanded'):key_edit(raw,self.evidence(raw,'customer_name'),'customer_name','customer_display_name')

    def test_concatenated_literals_rejected(self):
        raw=b'x={"customer_" "name":1}\n'
        with self.assertRaisesRegex(ContractError,'single string'):key_edit(raw,self.evidence(raw,'customer_name'),'customer_name','customer_display_name')

    def test_wrong_range_rejected(self):
        raw=b'x={"customer_name":1}\n';source=self.evidence(raw,'customer_name');source['start_column']+=1
        with self.assertRaisesRegex(ContractError,'exactly one'):key_edit(raw,source,'customer_name','customer_display_name')


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.cases=behavior_cases()

    def raw(self,api='new'):
        key='customer_name' if api=='old' else 'customer_display_name'
        return {'kind':'rename_behavior_observation','fixture_ready':True,'cases':[
            {'id':case['id'],'returncode':0,'stdout':json.dumps(case['expected']),'stderr':'',
             'requests':[{'method':'POST','path':'/invoices','body':{key:case['input']['customer'],'amount':case['input']['amount']},'status':422 if case['input']['amount']<0 else 201}]}
            for case in self.cases]}

    def test_real_shape_of_independent_observations_passes(self):
        self.assertTrue(all(r['status']=='passed' for r in compare_observations(self.raw(),self.cases,'new')))

    def test_printed_success_without_http_fails(self):
        raw=self.raw();raw['cases'][0]['requests']=[]
        self.assertEqual(compare_observations(raw,self.cases,'new')[0]['status'],'failed')

    def test_hardcoded_first_invoice_id_fails(self):
        raw=self.raw();raw['cases'][1]['stdout']=raw['cases'][0]['stdout']
        self.assertEqual(compare_observations(raw,self.cases,'new')[1]['status'],'failed')

    def test_changed_amount_fails(self):
        raw=self.raw();raw['cases'][0]['requests'][0]['body']['amount']=0
        self.assertEqual(compare_observations(raw,self.cases,'new')[0]['status'],'failed')

    def test_duplicate_case_rejected(self):
        raw=self.raw();raw['cases'][1]=copy.deepcopy(raw['cases'][0])
        with self.assertRaisesRegex(ContractError,'duplicate'):compare_observations(raw,self.cases,'new')

    def test_unready_fixture_rejected(self):
        raw=self.raw();raw['fixture_ready']=False
        with self.assertRaisesRegex(ContractError,'unready'):compare_observations(raw,self.cases,'new')

    def test_registered_regression_is_distinguished(self):
        raw=self.raw('old')
        for row,case in zip(raw['cases'],self.cases):
            if case['input']['amount']>=0:
                row['requests'][0]['status']=422;row['stdout']=json.dumps({'error':'missing_customer_display_name'})
        rows=compare_observations(raw,self.cases,'new')
        self.assertTrue(any(r['rename_regression_observed'] for r in rows))

    def test_unit_skips_or_empty_collection_cannot_pass(self):
        raw={'kind':'project_observation','fixture_ready':True,'returncode':0,'stdout':json.dumps({'kind':'unittest_results','cases':[]})}
        with self.assertRaises(ContractError):unit_observations(raw)


class VerdictTests(unittest.TestCase):
    def report(self):
        cases=behavior_cases();report={'stop_reason':'none','evidence_origin':'executed','input_integrity':True,'candidate_approval_valid':True,
            'cases':cases,'context':{'candidate_tree_hash':'candidate','original_tree_hash':'original'},'environment_hash':'env','fixture_hash':'fixture','checks':[]}
        for phase in ('old_baseline','new_original','new_candidate'):
            for kind in ('project_tests','behavior'):
                rows=[{'id':key,'status':'passed'} for key in (UNIT_IDS if kind=='project_tests' else [c['id'] for c in cases])]
                status='passed'
                if phase=='new_original' and kind=='behavior':
                    status='failed';rows[0].update(status='failed',rename_regression_observed=True)
                report['checks'].append({'phase':phase,'kind':kind,'status':status,'cases':rows,'source_hash':'candidate' if phase=='new_candidate' else 'original','environment_hash':'env','fixture_hash':'fixture'})
        return report

    def test_complete_fabricated_policy_vector(self):
        self.assertEqual(assess_verification(self.report()),'VERIFIED_PATCH')

    def test_incomplete_or_fabricated_origin_cannot_verify(self):
        report=self.report();report['evidence_origin']='illustrative'
        self.assertEqual(assess_verification(report),'VERIFICATION_INCOMPLETE')

    def test_missing_or_duplicate_check_cannot_verify(self):
        for change in ('missing','duplicate'):
            report=self.report()
            if change=='missing':report['checks'].pop()
            else:report['checks'].append(copy.deepcopy(report['checks'][0]))
            self.assertEqual(assess_verification(report),'VERIFICATION_INCOMPLETE')

    def test_stale_source_context_cannot_verify(self):
        report=self.report();report['checks'][-1]['source_hash']='wrong'
        self.assertEqual(assess_verification(report),'VERIFICATION_INCOMPLETE')

    def test_skipped_candidate_case_cannot_verify(self):
        report=self.report();report['checks'][-1]['cases'][0]['status']='skipped'
        self.assertEqual(assess_verification(report),'VERIFICATION_INCOMPLETE')

    def test_failed_candidate_is_patch_failed(self):
        report=self.report();report['checks'][-1]['status']='failed';report['checks'][-1]['cases'][0]['status']='failed'
        self.assertEqual(assess_verification(report),'PATCH_FAILED')

    def test_cancellation_cannot_verify(self):
        report=self.report();report['stop_reason']='cancelled'
        self.assertEqual(assess_verification(report),'CANCELLED')

    def test_unexplained_new_failure_needs_review(self):
        report=self.report()
        for row in report['checks']:
            for case in row['cases']:case.pop('rename_regression_observed',None)
        self.assertEqual(assess_verification(report),'NEEDS_REVIEW')


if __name__=='__main__':unittest.main(verbosity=2)
