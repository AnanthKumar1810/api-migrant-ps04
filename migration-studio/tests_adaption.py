"""Offline tests of review decisions, consent, provider I/O and training boundaries."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

import adaption_lab as lab
import adaption_review as advisor
from benchmarks.architecture_cases import cases
import engine
import response_verification
import server

CONFIG = {'ADAPTION_MODEL': 'test-model', 'ADAPTION_API_KEY': 'test-only-secret'}
RENAME = {'decision': 'review_rename', 'reason': 'Do these identifiers represent the same entity?'}
MAPPING = dict(decision='map_response', old_path='/total', new_path='/billing/amount_cents',
               transform='divide_by_100', reason='Confirm that legacy callers expect dollars.')


def envelope(message, finish='stop'):
    content = message if isinstance(message, str) else json.dumps(message)
    return io.BytesIO(json.dumps({'choices': [{'finish_reason': finish, 'message': {'content': content}}]}).encode())


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, CONFIG, clear=True))
        self.opener = self.enterContext(patch.object(advisor.urllib.request, 'build_opener')).return_value
        self.inputs = engine.sample_input()
        self.finding = engine.analyze(self.inputs)['findings'][0]

    def test_disabled_without_configuration(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(advisor.status()['configured'])
            with self.assertRaises(ValueError):
                advisor.review(self.inputs, self.finding)
        self.opener.open.assert_not_called()

    def test_cloud_request_minimizes_data(self):
        self.opener.open.return_value = envelope(RENAME)
        value = advisor.review(self.inputs, self.finding)
        req = self.opener.open.call_args.args[0]
        self.assertEqual(req.full_url, 'https://api.prod.adaptionlabs.ai/api/v1/chat/completions')
        self.assertEqual(req.get_header('Authorization'), 'Bearer test-only-secret')
        self.assertNotIn('test-only-secret', json.dumps(value))
        payload = json.loads(req.data)
        self.assertEqual(payload['model'], 'test-model')
        self.assertEqual(payload['messages'][0]['content'], advisor.prompt(dict(
            kind='request_field_mapping', old='user_id', new='customer_id', repair_supported=True)))
        for secret in (b'client.py', b'/customers', b'test-only-secret', b'import httpx'):
            self.assertNotIn(secret, req.data)

    def test_local_checkpoint_never_gets_adaption_key(self):
        self.opener.open.return_value = envelope(RENAME)
        with patch.dict(os.environ, {'ADAPTION_LOCAL_MODEL': 'migration-lora'}):
            self.assertTrue(advisor.review(self.inputs, self.finding)['local'])
        req = self.opener.open.call_args.args[0]
        self.assertEqual(req.full_url, 'http://127.0.0.1:8080/v1/chat/completions')
        self.assertIsNone(req.get_header('Authorization'))
        self.assertEqual(json.loads(req.data)['model'], 'migration-lora')

    def test_does_not_forward_credentials_on_redirect(self):
        self.assertIsNone(advisor._NoRedirect().redirect_request(None, None, 307, '', {}, 'https://example.test'))

    def test_invalid_truncated_oversized_and_extra_fields(self):
        for reply in [envelope('invalid'), envelope('{"decision":"a","decision":"manual_review","reason":"x"}'),
                      envelope(RENAME, 'length'), io.BytesIO(b' ' * 32002), envelope([]),
                      envelope(dict(RENAME, approved=True)), envelope(dict(RENAME, files={})),
                      envelope(dict(RENAME, reason='test-only-secret')), envelope(dict(RENAME, reason=''))]:
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                self.opener.open.return_value = reply
                advisor.review(self.inputs, self.finding)

    def test_http_error_hides_provider_payload_and_does_not_retry(self):
        self.opener.open.side_effect = HTTPError(advisor.API, 429, 'test-only-secret', {}, None)
        with self.assertRaisesRegex(ValueError, 'HTTP 429') as error:
            advisor.review(self.inputs, self.finding)
        self.assertNotIn('test-only-secret', str(error.exception))
        self.opener.open.assert_called_once()

    def test_only_supported_changes_can_be_recommended(self):
        self.opener.open.return_value = envelope(RENAME)
        with self.assertRaises(ValueError):
            advisor.review(self.inputs, dict(self.finding, repair_supported=False))
        with self.assertRaises(ValueError):
            advisor.validate(advisor.metadata(self.finding), MAPPING)

    def test_mapping_must_pass_real_validator(self):
        inputs = response_verification.sample()
        finding = engine.analyze(inputs)['findings'][0]
        self.opener.open.return_value = envelope(MAPPING)
        self.assertEqual(advisor.review(inputs, finding)['advice'], MAPPING)
        for bad in [dict(MAPPING, new_path='/unknown'), dict(MAPPING, transform='round'),
                    dict(MAPPING, old_path='/other')]:
            self.opener.open.return_value = envelope(bad)
            with self.assertRaises(ValueError):
                advisor.review(inputs, finding)
        inputs['files'][0]['content'] = 'pass'
        self.opener.open.return_value = envelope(MAPPING)
        with self.assertRaises(ValueError):
            advisor.review(inputs, finding)

    def test_manual_review_cannot_include_a_mapping(self):
        data = advisor.metadata(self.finding)
        with self.assertRaises(ValueError):
            advisor.validate(data, dict(MAPPING, decision='manual_review'))

    def test_evaluator_rejects_impossible_mappings_without_source(self):
        data = advisor.metadata(engine.analyze(response_verification.sample())['findings'][0])
        for field, transform in [(lab.field('billing/amount_cents', 'string'), 'divide_by_100'),
                                 (lab.field('billing/amount_cents', 'string'), 'identity'),
                                 (lab.field('billing/amount_cents', 'integer', False), 'divide_by_100'),
                                 (lab.field('total', 'number'), 'identity')]:
            with self.subTest(field=field, transform=transform), self.assertRaises(ValueError):
                advisor.validate(dict(data, new=[field]), dict(MAPPING, transform=transform, new_path=field['path']))


class ReviewWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, CONFIG, clear=True))
        self.workflow = server.Workflow(self.enterContext(tempfile.TemporaryDirectory()))
        self.addCleanup(self.workflow.lock_file.close)
        self.run_data = self.workflow.analyze(engine.sample_input())
        self.body = dict(revision=1, finding_id=self.run_data['analysis']['findings'][0]['id'], review_consent=True)

    def test_consent_revision_and_finding_checked_before_network(self):
        with patch.object(advisor, 'infer') as call:
            for change in [dict(review_consent=False), dict(review_consent=1), dict(revision=True),
                           dict(revision=0), dict(finding_id='unknown')]:
                with self.assertRaises((ValueError, RuntimeError)):
                    self.workflow.advise(self.run_data['id'], {**self.body, **change})
            call.assert_not_called()

    def test_review_is_read_only_and_uses_server_snapshot(self):
        original = copy.deepcopy(self.run_data)
        with patch.object(advisor, 'infer', return_value=RENAME) as call:
            result = self.workflow.advise(original['id'], dict(self.body, prompt='not-a-real-prompt'))
            self.assertEqual(result['advice'], RENAME)
            self.assertNotIn('not-a-real-prompt', str(call.call_args))
        self.assertEqual(self.workflow.get(original['id']), original)

    def test_preview_is_local_read_only_and_excludes_sensitive_context(self):
        inputs = response_verification.sample()
        schema = inputs['new_spec']['paths']['/invoice']['get']['responses']['200']['content']['application/json']['schema']
        schema['properties']['billing']['properties']['note'] = {
            'type': 'string', 'example': 'private-example', 'description': 'private-description'}
        inputs['files'][0]['content'] += '\n# private-source\n'
        run = self.workflow.analyze(inputs)
        original = copy.deepcopy(run)
        finding = run['analysis']['findings'][0]
        body = dict(revision=run['revision'], finding_id=finding['id'], metadata={'extra': 'private-client-data'},
                    review_consent=True)
        with patch.object(advisor, 'infer') as call:
            preview = self.workflow.preview_advice(run['id'], body)
            call.assert_not_called()
        self.assertEqual(self.workflow.get(run['id']), original)
        self.assertEqual(set(preview), {'finding_id', 'metadata', 'prompt_sha256'})
        self.assertEqual(preview['metadata'], dict(
            kind='response_changed', repair_supported=False,
            old=[lab.field('total', 'number')],
            new=[lab.field('billing/amount_cents', 'integer'), lab.field('billing/note', required=False)]))
        for token in ('private-', 'https://', 'invoice.example.test', 'client.py', 'test-only-secret', 'httpx'):
            self.assertNotIn(token, json.dumps(preview))
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.workflow.preview_advice(run['id'], body), preview)

    def test_preview_matches_sent_prompt_and_stale_preview_stops_before_inference(self):
        run_id = self.run_data['id']
        with patch.object(advisor, 'infer', return_value=RENAME) as call:
            preview = self.workflow.preview_advice(run_id, self.body)
            for change in (dict(revision=0), dict(revision=True), dict(finding_id='unknown')):
                with self.assertRaises((RuntimeError, ValueError)):
                    self.workflow.preview_advice(run_id, {**self.body, **change})
            with self.assertRaisesRegex(RuntimeError, 'stale'):
                self.workflow.advise(run_id, dict(self.body, prompt_sha256='wrong'))
            with self.assertRaises(ValueError):
                self.workflow.advise(run_id, dict(self.body, review_consent=False, prompt_sha256=preview['prompt_sha256']))
            call.assert_not_called()
            result = self.workflow.advise(run_id, dict(self.body, prompt_sha256=preview['prompt_sha256']))
            call.assert_called_once()
            self.assertEqual(preview['metadata'], call.call_args.args[0])
            self.assertEqual(preview['prompt_sha256'], result['prompt_sha256'])

    def test_changed_revision_during_preview_is_rejected(self):
        def changed(finding):
            self.run_data['revision'] += 1
            return {}
        with patch.object(advisor, 'preview', side_effect=changed), self.assertRaisesRegex(RuntimeError, 'stale'):
            self.workflow.preview_advice(self.run_data['id'], self.body)

    def test_concurrent_revision_discards_advice(self):
        def changed(*args):
            self.run_data['revision'] += 1
            return RENAME
        with patch.object(advisor, 'infer', side_effect=changed), self.assertRaisesRegex(RuntimeError, 'stale'):
            self.workflow.advise(self.run_data['id'], self.body)


class TrainingTests(unittest.TestCase):
    def test_training_labels_are_valid_and_benchmark_stays_separate(self):
        train = lab.rows()
        prompts = {r['prompt'] for r in train}
        self.assertEqual(len(prompts), 450)
        self.assertEqual(train, lab.rows())
        self.assertTrue(set(lab.TRAIN).isdisjoint(lab.HOLDOUT))
        for meta, answer in lab.cases(lab.TRAIN + lab.HOLDOUT):
            self.assertEqual(advisor.validate(meta, answer), answer)
        for item in cases():
            for finding in engine.analyze(item['input'])['findings']:
                self.assertNotIn(advisor.prompt(advisor.metadata(finding)), prompts)

    def test_only_synthetic_training_split_uploaded(self):
        client = Mock()
        client.datasets.upload_file.return_value.dataset_id = 'synthetic'
        client.datasets.wait_for_completion.return_value.status = 'succeeded'
        client.datasets.wait_for_completion.return_value.dataset_id = 'synthetic'
        client.datasets.wait_for_completion.return_value.row_count = 450
        seen = []
        def capture(path, **kwargs):
            seen.extend(json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines())
            self.assertEqual(kwargs['processing_mode'], 'raw')
            return client.datasets.upload_file.return_value
        client.datasets.upload_file.side_effect = capture
        with contextlib.redirect_stdout(io.StringIO()):
            lab.train(client)
        self.assertEqual(seen, lab.rows())
        self.assertEqual(client.autoscientist.create.call_args.kwargs['max_iterations'], 1)
        self.assertEqual(client.autoscientist.create.call_args.kwargs['dataset_id'], 'synthetic')

    def test_incomplete_upload_blocks_training(self):
        client = Mock()
        client.datasets.wait_for_completion.return_value.status = 'failed'
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
            lab.train(client, dataset_id='existing')
        client.autoscientist.create.assert_not_called()
        client.datasets.upload_file.assert_not_called()

    def test_unexpected_dataset_blocks_training_even_when_counts_match(self):
        client = Mock()
        client.datasets.wait_for_completion.return_value = Mock(status='succeeded', dataset_id='other', row_count=450)
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
            lab.train(client, dataset_id='expected')
        client.autoscientist.create.assert_not_called()

    def test_launch_record_blocks_repeated_runs_after_success_or_lost_response(self):
        for lost in (False, True):
            with self.subTest(lost=lost), tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
                client = Mock()
                client.datasets.upload_file.return_value.dataset_id = 'synthetic'
                client.datasets.wait_for_completion.return_value = Mock(
                    status='succeeded', dataset_id='synthetic', row_count=450)
                launch = client.autoscientist.create
                if lost:
                    launch.side_effect = TimeoutError('lost response')
                    with self.assertRaises(TimeoutError):
                        lab.start_once(client, Path(tmp))
                else:
                    launch.return_value = SimpleNamespace(id='one', dataset_id='synthetic')
                    self.assertEqual(lab.start_once(client, Path(tmp))['id'], 'one')
                saved = json.loads((Path(tmp) / 'latest-run.json').read_text(encoding='utf-8'))
                self.assertEqual(saved['dataset_id'], 'synthetic')
                self.assertEqual(saved.get('phase') if lost else saved.get('id'), 'launch_requested' if lost else 'one')
                for dataset in (None, 'synthetic'):
                    with self.assertRaisesRegex(ValueError, 'already recorded'):
                        lab.start_once(client, Path(tmp), dataset_id=dataset)
                client.datasets.upload_file.assert_called_once()
                launch.assert_called_once()

    def test_evaluation_request_ceiling_and_false_suggestions(self):
        with patch.dict(os.environ, CONFIG, clear=True), patch.object(advisor, 'infer', return_value=RENAME) as call:
            for limit in (True, 0, -1, 76):
                with self.assertRaises(ValueError):
                    lab.evaluate(limit)
            call.assert_not_called()
            score = lab.evaluate(75)
            self.assertEqual(call.call_count, 75)
            self.assertEqual(score['false_suggestions'], 10)

    def test_evaluator_counts_invalid_and_wrong_decisions(self):
        with patch.dict(os.environ, CONFIG, clear=True), patch.object(advisor, 'infer', return_value={'oops':True}):
            result = lab.evaluate(5)
        self.assertEqual((result['cases'], result['invalid'], result['exact']), (5, 5, 0))


class AgentLauncherTests(unittest.TestCase):
    def test_wrong_branch_and_dirty_checkout_stop_before_agent(self):
        import oxcode_review as agent
        for state in [['main'], [agent.BRANCH, ' M unrelated.py']]:
            with self.subTest(state=state), patch.object(agent, 'git', side_effect=state), self.assertRaises(ValueError):
                agent.preflight()

    def test_no_commit_wrong_parent_and_outside_project_are_rejected(self):
        import oxcode_review as agent
        for state in [[agent.BRANCH, 'old parent'], [agent.BRANCH, 'new old', 'other/file.py'],
                      [agent.BRANCH, 'new old', 'migration-studio/.adaption/latest-run.json'],
                      [agent.BRANCH, 'new old', 'migration-studio/server.py\nmigration-studio/oxcode_review.py'],
                      [agent.BRANCH, 'new old parent']]:
            with self.subTest(state=state), patch.object(agent, 'git', side_effect=state), self.assertRaises(ValueError):
                agent.check_commit('old')

    def test_preview_does_not_launch_the_agent(self):
        import oxcode_review as agent
        with patch.object(agent, 'preflight', return_value='previous'), patch.object(agent.sys, 'argv', ['preview']), \
             patch.object(agent.subprocess, 'run') as execute, contextlib.redirect_stdout(io.StringIO()):
            agent.main()
        execute.assert_not_called()

    def test_failed_login_prevents_agent_run_and_strips_unrelated_credentials(self):
        import oxcode_review as agent
        env = dict(CONFIG, GITHUB_TOKEN='test-token', OXCODE_API_KEY='test-login')
        with patch.dict(os.environ, env, clear=True), patch.object(agent, 'preflight', return_value='old'), \
             patch.object(agent.shutil, 'which', return_value='oxcode'), \
             patch.object(agent.sys, 'argv', ['launcher', '--confirm-run']), \
             patch.object(agent.subprocess, 'run', return_value=SimpleNamespace(returncode=4)) as execute, \
             self.assertRaisesRegex(ValueError, 'sign-in'):
            agent.main()
        execute.assert_called_once()
        self.assertEqual(execute.call_args.args[0], ['oxcode', 'whoami'])
        self.assertEqual(execute.call_args.kwargs['env'], {'OXCODE_API_KEY': 'test-login'})

    def test_authorized_run_checks_one_commit_and_runs_tests(self):
        import oxcode_review as agent
        with patch.object(agent, 'preflight', side_effect=['old', 'new']), \
             patch.object(agent.shutil, 'which', return_value='oxcode'), \
             patch.object(agent.sys, 'argv', ['launcher', '--confirm-run']), \
             patch.object(agent, 'git', side_effect=[agent.BRANCH, 'new old', 'migration-studio/static/app.js', '']), \
             patch.object(agent.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as execute, \
             contextlib.redirect_stdout(io.StringIO()):
            agent.main()
        commands = [call.args[0] for call in execute.call_args_list]
        self.assertEqual(len(commands), 4)
        self.assertIn('--task-file', commands[1])
        self.assertIn('--no-mcp', commands[1])
        self.assertNotIn('--full-access', commands[1])
        self.assertNotIn('--no-attribution', commands[1])
        self.assertEqual(commands[2][1:], ['-m', 'unittest', 'tests_adaption'])
        self.assertEqual(commands[3], ['node', '--check', 'static/app.js'])
