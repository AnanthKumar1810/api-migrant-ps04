"""Review lifecycle and bounded model-feedback checks; provider calls are mocked."""
import copy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine
import model
import server
import tests_model


class RetryTests(unittest.TestCase):
    def setUp(self):
        self.helper = tests_model.ModelTests()
        self.helper.setUp()

    def test_invalid_then_valid_uses_exact_feedback_and_review_comment(self):
        h = self.helper
        wrong = {path: content + '\n# unrelated edit\n' for path, content in h.changed.items()}
        responses = [h.response('gemini', {'explanation': 'Too broad', 'files': wrong}),
                     h.response('gemini', {'explanation': 'Only the confirmed edit', 'files': h.changed})]
        feedback = [{'comment': 'Keep the original helper and variable name.'}]
        with patch.dict(os.environ, h.environment('gemini'), clear=True), patch('urllib.request.urlopen', side_effect=responses) as call:
            result = model.propose(h.inputs, h.finding, h.expected, feedback=feedback, max_attempts=3)
        self.assertEqual([a['status'] for a in result['attempts']], ['rejected', 'accepted'])
        prompt = json.loads(call.call_args_list[1].args[0].data)['contents'][0]['parts'][0]['text']
        self.assertIn('exceeded or differed', prompt)
        self.assertIn('Keep the original helper', prompt)
        self.assertIn('unrelated edit', prompt)
        self.assertEqual(call.call_count, 2)
        self.assertEqual(json.loads(call.call_args.args[0].data)['generationConfig']['temperature'], 0)

    def test_retry_budget_stops_after_three_invalid_proposals(self):
        h = self.helper
        responses = [io.BytesIO(b'not JSON') for _ in range(3)]
        with patch.dict(os.environ, h.environment('gemini'), clear=True), patch('urllib.request.urlopen', side_effect=responses) as call:
            with self.assertRaises(model.ProposalError) as raised:
                model.propose(h.inputs, h.finding, h.expected, max_attempts=3)
        self.assertEqual(len(raised.exception.attempts), 3)
        self.assertEqual(call.call_count, 3)
        self.assertTrue(all(a['status'] == 'rejected' for a in raised.exception.attempts))

    def test_provider_authentication_failure_does_not_retry(self):
        h = self.helper
        with patch.dict(os.environ, h.environment('gemini'), clear=True), patch('urllib.request.urlopen', side_effect=HTTPError('https://example.test', 401, '', {}, None)) as call:
            with self.assertRaises(model.ProposalError) as raised:
                model.propose(h.inputs, h.finding, h.expected, max_attempts=3)
        self.assertEqual(call.call_count, 1)
        self.assertNotIn('synthetic-unit-test-key', json.dumps(raised.exception.attempts))

    def test_invalid_budget_has_no_network_call(self):
        h = self.helper
        with patch.dict(os.environ, h.environment('gemini'), clear=True), patch('urllib.request.urlopen') as call:
            for budget in (0, 4, True, '3'):
                with self.assertRaises(ValueError):
                    model.propose(h.inputs, h.finding, h.expected, max_attempts=budget)
        call.assert_not_called()

    def test_extra_test_file_never_enters_accepted_candidate(self):
        h = self.helper
        messages = [{'explanation': 'Weaken test', 'files': {**h.changed, 'tests/test_api.py': 'assert True\n'}},
                    {'explanation': 'Preserve all tests', 'files': h.changed}]
        with patch.dict(os.environ, h.environment('openai'), clear=True), patch('urllib.request.urlopen', side_effect=[h.response('openai', m) for m in messages]):
            result = model.propose(h.inputs, h.finding, h.expected, max_attempts=2)
        self.assertEqual(len(result['attempts']), 2)
        self.assertEqual(result['attempts'][0]['status'], 'rejected')
        self.assertNotIn('tests/test_api.py', [f['path'] for f in h.expected['files']])


class ReviewLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.workflow = server.Workflow(self.temp.name)
        self.initial = self.workflow.analyze(engine.sample_input())

    def tearDown(self):
        self.workflow.lock_file.close()
        self.temp.cleanup()

    def act(self, run, action, **body):
        return self.workflow.act(run['id'], action, {'revision': run['revision'], **body})

    def candidate(self, run=None, **extra):
        run = run or self.initial
        finding = next(f for f in run['analysis']['findings'] if f['repair_supported'])
        return self.act(run, 'candidate', finding_id=finding['id'], mapping_confirmed=True, **extra)

    def approve(self, run):
        return self.act(run, 'approve', reviewed=True, candidate_hash=run['candidate']['candidate_hash'])

    def test_rejection_preserves_diff_comment_and_new_attempt_needs_approval(self):
        run = self.approve(self.candidate())
        old_input = copy.deepcopy(run['input'])
        previous_diff = run['candidate']['diff']
        run = self.act(run, 'reject', review_comment='Preserve the variable name; explain the contract link.')
        self.assertIsNone(run['candidate'])
        self.assertEqual(run['candidate_history'][0]['diff'], previous_diff)
        self.assertEqual(run['candidate_history'][0]['decision'], 'rejected')
        self.assertIn('variable name', run['review_feedback'][0]['comment'])
        run = self.candidate(run)
        self.assertFalse(run['approved'])
        self.assertEqual(len(run['candidate_history']), 2)
        self.assertEqual(run['input'], old_input)

    def test_comment_revokes_approval_and_blocks_stale_action(self):
        old = self.approve(self.candidate())
        run = self.act(old, 'comment', review_comment='Please check the affected call site.')
        self.assertFalse(run['approved'])
        self.assertIsNone(run['approval'])
        self.assertEqual(run['file_states'][0]['state'], 'AWAITING_APPROVAL')
        with self.assertRaisesRegex(RuntimeError, 'stale'):
            self.act(old, 'approve', reviewed=True, candidate_hash=old['candidate']['candidate_hash'])

    def test_model_receives_review_context_and_explicit_attempt_budget(self):
        run = self.act(self.candidate(), 'reject', review_comment='Keep comments unchanged.')
        with patch('model.propose', return_value={'mode': 'ai_assisted', 'explanation': 'Confirmed exact edit', 'attempts': []}) as call:
            run = self.candidate(run, use_model=True, model_consent=True, proposal_attempts=3)
        self.assertEqual(call.call_args.kwargs['max_attempts'], 3)
        self.assertEqual(call.call_args.kwargs['feedback'][-1]['comment'], 'Keep comments unchanged.')
        self.assertFalse(run['approved'])

    def test_failed_generation_persists_trace_and_requires_reload(self):
        failure = model.ProposalError('Synthetic validator failure', [{'attempt': 1, 'status': 'rejected'}])
        with patch('model.propose', side_effect=failure):
            with self.assertRaises(model.ProposalError) as raised:
                self.candidate(use_model=True, model_consent=True, proposal_attempts=2)
        self.assertTrue(raised.exception.reload_required)
        saved = self.workflow.get(self.initial['id'])
        self.assertEqual(saved['revision'], 2)
        self.assertIsNone(saved['candidate'])
        self.assertEqual(saved['events'][-1]['action'], 'proposal_validation_failed')
        self.assertEqual(len(saved['generation_failures']), 1)

    def test_trace_rejects_altered_event_and_truncation(self):
        run = self.candidate()
        original = copy.deepcopy(run)
        run['events'][0]['action'] = 'invented_approval'
        with self.assertRaisesRegex(RuntimeError, 'trace'):
            self.workflow.get(run['id'])
        self.workflow.runs[run['id']] = copy.deepcopy(original)
        self.workflow.runs[run['id']]['events'].pop()
        with self.assertRaisesRegex(RuntimeError, 'activity head'):
            self.workflow.get(run['id'])

    def test_review_history_tampering_is_detected(self):
        run = self.candidate()
        run['candidate_history'][0]['diff'] = 'invented diff'
        with self.assertRaisesRegex(RuntimeError, 'review history'):
            self.workflow.export(run['id'])

    def test_comment_requires_bounded_text_and_existing_candidate(self):
        with self.assertRaises(ValueError):
            self.act(self.initial, 'comment', review_comment='No candidate yet')
        run = self.candidate()
        for comment in ('', 'x' * 2001, 42):
            with self.assertRaises(ValueError):
                self.act(run, 'comment', review_comment=comment)
        self.assertEqual(self.workflow.get(run['id'])['revision'], run['revision'])

    def test_failed_verification_remains_failed_without_model_repair(self):
        run = self.approve(self.candidate())
        failure = {'status': 'failed', 'candidate_hash': run['candidate']['candidate_hash'], 'matrix': [], 'reason': 'Declared check failed'}
        with patch('engine.verify', return_value=failure), patch('model.propose') as call:
            run = self.act(run, 'verify', execute_confirmed=True)
        call.assert_not_called()
        self.assertEqual(run['file_states'][0]['state'], 'CHECKS_FAILED')
        self.assertEqual(self.workflow.export(run['id'])['verification_status'], 'not_verified')


if __name__ == '__main__':
    unittest.main(verbosity=2)
