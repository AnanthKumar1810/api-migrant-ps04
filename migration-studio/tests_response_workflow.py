"""Real HTTP response-mapping workflow, approvals, data/code verdicts and downloads."""
import copy
import json
from pathlib import Path
import sys
import unittest
from urllib.request import urlopen
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_workflow as existing


class ResponseWorkflowTests(unittest.TestCase):
    setUpClass = classmethod(existing.WorkflowTests.setUpClass.__func__)
    tearDownClass = classmethod(existing.WorkflowTests.tearDownClass.__func__)
    start_server = classmethod(existing.WorkflowTests.start_server.__func__)
    stop_server = classmethod(existing.WorkflowTests.stop_server.__func__)
    call = existing.WorkflowTests.call
    ok = existing.WorkflowTests.ok
    rejected = existing.WorkflowTests.rejected

    def analyzed(self, inputs=None):
        return self.ok('/api/analyze', {'input': inputs or self.ok('/api/response-sample')})

    def mapping(self, transform='divide_by_100'):
        return {'version': 1, 'old_path': '/total', 'new_path': '/billing/amount_cents',
                'transform': transform, 'rationale': 'Confirmed cents to major units; keep the public numeric result and service label.'}

    def route(self, run, action):
        return '/api/runs/' + run['id'] + '/' + action

    def mapped(self, run=None, transform='divide_by_100'):
        run = run or self.analyzed()
        finding = next(f for f in run['analysis']['findings'] if f['kind'] == 'response_changed')
        return self.ok(self.route(run, 'map-response'), {'revision': run['revision'], 'finding_id': finding['id'],
            'mapping': self.mapping(transform), 'semantics_confirmed': True})

    def candidate(self, run=None):
        run = run or self.mapped()
        return self.ok(self.route(run, 'candidate'), {'revision': run['revision'],
            'finding_id': run['semantic_mapping']['finding_id'], 'mapping_confirmed': True})

    def approved(self, run=None):
        run = run or self.candidate()
        return self.ok(self.route(run, 'approve'), {'revision': run['revision'], 'reviewed': True,
            'candidate_hash': run['candidate']['candidate_hash'], 'semantic_mapping_hash': run['candidate']['semantic_mapping_hash']})

    def data_checked(self, run=None, examples=None):
        run = run or self.approved()
        return self.ok(self.route(run, 'verify-examples'), {'revision': run['revision'],
            'examples': self.ok('/api/response-example-cases') if examples is None else examples, 'examples_confirmed': True})

    def test_01_semantic_confirmation_is_required_and_invalid_input_preserves_revision(self):
        run = self.analyzed()
        finding = next(f for f in run['analysis']['findings'] if f['kind'] == 'response_changed')
        self.rejected(self.route(run, 'map-response'), {'revision': run['revision'], 'finding_id': finding['id'],
            'mapping': self.mapping(), 'semantics_confirmed': False})
        after = self.ok('/api/runs/' + run['id'])
        self.assertIsNone(after['semantic_mapping'])
        self.assertEqual(after['revision'], run['revision'])

    def test_02_data_only_pass_never_claims_application_verification(self):
        run = self.data_checked()
        self.assertEqual(run['verification']['status'], 'data_passed')
        exported = self.ok(self.route(run, 'export'))
        self.assertEqual(exported['verification_status'], 'passed_mapping_examples_only')
        self.assertFalse(exported['application_code_verified'])
        self.assertFalse(exported['run']['verification']['executed'])
        self.assertEqual(run['file_states'][0]['state'], 'MAPPING_EXAMPLES_PASSED_CODE_UNVERIFIED')

    def test_03_wrong_conversion_fails_data_checks(self):
        run = self.approved(self.candidate(self.mapped(transform='identity')))
        run = self.data_checked(run)
        self.assertEqual(run['verification']['status'], 'data_failed')
        self.assertEqual(self.ok(self.route(run, 'export'))['verification_status'], 'not_verified')

    def test_04_changing_mapping_clears_candidate_approval_and_results(self):
        previous = self.data_checked()
        run = self.mapped(previous, transform='identity')
        self.assertIsNone(run['candidate'])
        self.assertFalse(run['approved'])
        self.assertIsNone(run['verification'])
        self.assertEqual(len(run['semantic_mapping_history']), 2)
        self.rejected(self.route(run, 'approve'), {'revision': previous['revision'], 'reviewed': True,
            'candidate_hash': previous['candidate']['candidate_hash'], 'semantic_mapping_hash': previous['candidate']['semantic_mapping_hash']})

    def test_05_rejection_preserves_mapping_and_diff_but_requires_new_approval(self):
        previous = self.approved()
        run = self.ok(self.route(previous, 'reject'), {'revision': previous['revision'], 'review_comment': 'Preserve the downstream service contract.'})
        self.assertIsNone(run['candidate'])
        self.assertEqual(run['candidate_history'][0]['decision'], 'rejected')
        self.assertEqual(run['candidate_history'][0]['semantic_mapping'], previous['semantic_mapping'])
        run = self.candidate(run)
        self.assertFalse(run['approved'])

    def test_06_approval_is_bound_to_mapping_hash(self):
        run = self.candidate()
        self.rejected(self.route(run, 'approve'), {'revision': run['revision'], 'reviewed': True,
            'candidate_hash': run['candidate']['candidate_hash']})
        self.rejected(self.route(run, 'approve'), {'revision': run['revision'], 'reviewed': True,
            'candidate_hash': run['candidate']['candidate_hash'], 'semantic_mapping_hash': 'wrong'})
        self.assertFalse(self.ok('/api/runs/' + run['id'])['approved'])

    def test_07_custom_source_can_check_data_but_never_execute(self):
        inputs = self.ok('/api/response-sample')
        inputs['files'][0]['content'] += '\nraise RuntimeError("UPLOADED_SOURCE_EXECUTED")\n'
        run = self.approved(self.candidate(self.mapped(self.analyzed(inputs))))
        self.assertFalse(run['verification_supported'])
        self.rejected(self.route(run, 'verify'), {'revision': run['revision'], 'execute_confirmed': True})
        run = self.data_checked(run)
        self.assertEqual(run['verification']['status'], 'data_passed')
        self.assertFalse(run['verification']['application_code_executed'])

    def test_08_malformed_duplicate_and_nonfinite_examples_do_not_mutate_state(self):
        run = self.approved()
        for raw in ('not JSON', '[{"name":"a","name":"b"}]', '[{"name":"a","old_response":{},"new_response":{},"expected":NaN}]'):
            self.rejected(self.route(run, 'verify-examples'), {'revision': run['revision'], 'examples_json': raw, 'examples_confirmed': True})
        after = self.ok('/api/runs/' + run['id'])
        self.assertEqual(after['revision'], run['revision'])
        self.assertIsNone(after['verification'])

    def test_09_data_checks_require_separate_review_confirmation(self):
        run = self.approved()
        self.rejected(self.route(run, 'verify-examples'), {'revision': run['revision'], 'examples': self.ok('/api/response-example-cases')})
        self.assertIsNone(self.ok('/api/runs/' + run['id'])['verification'])

    def test_10_registered_profile_runs_real_two_file_checks_and_exports_junit(self):
        run = self.approved()
        run = self.ok(self.route(run, 'verify'), {'revision': run['revision'], 'execute_confirmed': True})
        self.assertEqual(run['verification']['status'], 'passed', run['verification'])
        self.assertEqual([r['passed'] for r in run['verification']['matrix']], [6, 0, 6])
        exported = self.ok(self.route(run, 'export'))
        self.assertTrue(exported['application_code_verified'])
        with urlopen(self.base + self.route(run, 'junit'), timeout=10) as response:
            xml = ET.fromstring(response.read())
            self.assertIn('-junit.xml', response.headers['Content-Disposition'])
        self.assertEqual(len(xml.findall('testsuite')), 3)
        self.assertEqual(len(xml.findall('.//testcase')), 18)
        self.assertEqual(len(xml.findall('.//failure')), 6)

    def test_11_mapping_and_trace_survive_restart_and_detect_tampering(self):
        run = self.candidate()
        self.stop_server()
        path = Path(self.temp.name) / (run['id'] + '.json')
        stored = json.loads(path.read_text(encoding='utf-8'))
        self.start_server()
        self.assertEqual(self.ok('/api/runs/' + run['id'])['semantic_mapping'], run['semantic_mapping'])
        self.stop_server()
        stored['semantic_mapping']['transform'] = 'identity'
        path.write_text(json.dumps(stored), encoding='utf-8')
        self.start_server()
        self.rejected('/api/runs/' + run['id'], None)
        self.rejected(self.route(run, 'export'), None)

    def test_12_data_only_checks_do_not_offer_junit_application_tests(self):
        run = self.data_checked()
        self.rejected(self.route(run, 'junit'), None)

    def test_13_formulas_and_unrelated_mapping_fields_are_rejected(self):
        run = self.analyzed()
        finding = next(f for f in run['analysis']['findings'] if f['kind'] == 'response_changed')
        for mapping in ({**self.mapping(), 'transform': 'eval'}, {**self.mapping(), 'shell': 'echo test'}):
            self.rejected(self.route(run, 'map-response'), {'revision': run['revision'], 'finding_id': finding['id'], 'mapping': mapping, 'semantics_confirmed': True})
        self.assertEqual(self.ok('/api/runs/' + run['id'])['revision'], run['revision'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
