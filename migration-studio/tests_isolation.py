"""Offline plan validation and REAL Linux boundary / custom HTTP workflow checks.

Requires WSL2 Ubuntu (Windows) or Linux x86-64 with bubblewrap. No mocked
qualification is accepted in the integration suite; missing setup fails it.
"""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import isolated_verification as isolation
from isolation import worker
import tests_response_workflow as response
import test_workflow as existing

EXAMPLE = json.loads((ROOT / 'fixtures/custom-project.json').read_text(encoding='utf-8'))


class PlanTests(unittest.TestCase):
    def test_parses_without_executing_test_source(self):
        value = copy.deepcopy(EXAMPLE['plan'])
        value['files'][0]['content'] = 'raise RuntimeError("MUST_NOT_EXECUTE_ON_HOST")'
        self.assertEqual(isolation.plan(value, EXAMPLE['input']['files'])['framework'], 'unittest')

    def test_rejects_paths_collisions_commands_and_bad_limits(self):
        for name in ('../test_escape.py', '/test_escape.py', 'C:\\test_bad.py', 'test_a/../test_a.py', 'client.py'):
            value = copy.deepcopy(EXAMPLE['plan'])
            value['files'][0]['path'] = name
            with self.assertRaises(ValueError): isolation.plan(value, EXAMPLE['input']['files'])
        for timeout in (True, 0, 21, '10'):
            with self.assertRaises(ValueError): isolation.plan({**EXAMPLE['plan'], 'timeout_seconds': timeout}, EXAMPLE['input']['files'])
        with self.assertRaises(ValueError): isolation.plan({**EXAMPLE['plan'], 'command': 'pytest'}, [])

    def test_duplicate_and_oversize_and_syntax_tests_rejected(self):
        value = copy.deepcopy(EXAMPLE['plan'])
        value['files'] *= 2
        with self.assertRaises(ValueError): isolation.plan(value, [])
        for content in ('#' * 128001, ''):
            with self.assertRaises(ValueError): isolation.plan({'files': [{'path': 'test_large.py', 'content': content}], 'timeout_seconds': 10}, [])
        with self.assertRaises(SyntaxError): isolation.plan({'files': [{'path': 'test_bad.py', 'content': 'invalid python !!!'}], 'timeout_seconds': 10}, [])

    def test_no_fallback_when_worker_is_unavailable(self):
        with patch.object(isolation.subprocess, 'run', side_effect=OSError('unavailable')):
            with self.assertRaisesRegex(ValueError, 'not run on the host'): isolation.doctor()


class LauncherPolicyTests(unittest.TestCase):
    """Exercise broker decisions separately from the real integration tests."""

    def setUp(self):
        self.enterContext(patch.object(worker.sys, 'platform', 'linux'))
        self.enterContext(patch.object(worker.platform, 'machine', return_value='x86_64'))
        self.execute = self.enterContext(patch.object(worker, 'execute'))
        self.valid = dict(status='passed', checks=dict.fromkeys(worker.REQUIRED_CHECKS, True))
        self.denied = dict(status='failed', log='bwrap: loopback: Failed to create NETLINK_ROUTE socket: Operation not permitted')

    def test_normal_probe_keeps_bubblewrap_default(self):
        self.execute.return_value = self.valid
        self.assertEqual(worker.qualify()['network_launcher'], worker.BWRAP)
        self.execute.assert_called_once()
        self.assertEqual(worker.sandbox_command(worker.BWRAP), ['/usr/bin/bwrap', '--unshare-all'])

    def test_loopback_error_requires_a_second_isolated_probe(self):
        self.execute.side_effect = [self.denied, self.valid]
        self.assertEqual(worker.qualify()['network_launcher'], worker.OFFLINE_NET)
        self.assertEqual([(c.args[3], c.kwargs['network']) for c in self.execute.call_args_list],
                         [('probe', worker.BWRAP), ('probe', worker.OFFLINE_NET)])
        command = worker.sandbox_command(worker.OFFLINE_NET)
        self.assertEqual(command[0], '/usr/bin/unshare')
        self.assertLess(command.index('--net'), command.index('/usr/bin/bwrap'))

    def test_unrelated_startup_failure_never_selects_another_launcher(self):
        self.execute.return_value = dict(status='failed', log='bwrap: Failed to create user namespace')
        with self.assertRaisesRegex(ValueError, 'qualification failed'):
            worker.qualify()
        self.execute.assert_called_once()

    def test_missing_or_failed_boundary_check_blocks_offline_launcher(self):
        for key in ('private_network_namespace', 'socket_family_2_blocked', 'seccomp_active'):
            for value in (False, None):
                with self.subTest(key=key, value=value):
                    checks = self.valid['checks'].copy()
                    if value is None:
                        del checks[key]
                    else:
                        checks[key] = value
                    self.execute.side_effect = [self.denied, dict(status='passed', checks=checks)]
                    with self.assertRaisesRegex(ValueError, 'qualification failed'):
                        worker.qualify()

    def test_missing_unshare_blocks_custom_execution(self):
        self.execute.side_effect = [self.denied, FileNotFoundError(2, 'missing', '/usr/bin/unshare')]
        with self.assertRaisesRegex(ValueError, 'util-linux'):
            worker.qualify()
        self.assertEqual(self.execute.call_count, 2)


class RealIsolationWorkflowTests(unittest.TestCase):
    setUpClass = classmethod(existing.WorkflowTests.setUpClass.__func__)
    tearDownClass = classmethod(existing.WorkflowTests.tearDownClass.__func__)
    start_server = classmethod(existing.WorkflowTests.start_server.__func__)
    stop_server = classmethod(existing.WorkflowTests.stop_server.__func__)
    call = existing.WorkflowTests.call
    ok = existing.WorkflowTests.ok
    rejected = existing.WorkflowTests.rejected
    route = response.ResponseWorkflowTests.route
    mapping = response.ResponseWorkflowTests.mapping
    analyzed = response.ResponseWorkflowTests.analyzed
    mapped = response.ResponseWorkflowTests.mapped
    candidate = response.ResponseWorkflowTests.candidate

    def prepared(self, plan=None, transform='divide_by_100'):
        run = self.candidate(self.mapped(self.analyzed(copy.deepcopy(EXAMPLE['input'])), transform))
        return self.ok(self.route(run, 'verification-plan'), {'revision': run['revision'],
            'plan': copy.deepcopy(EXAMPLE['plan']) if plan is None else plan, 'tests_reviewed': True})

    def approve(self, run):
        return self.ok(self.route(run, 'approve'), {'revision': run['revision'], 'reviewed': True,
            'candidate_hash': run['candidate']['candidate_hash'], 'semantic_mapping_hash': run['candidate']['semantic_mapping_hash'],
            'verification_plan_hash': run['verification_plan_hash']})

    def execute(self, run):
        return self.ok(self.route(run, 'verify-custom'), {'revision': run['revision'], 'execute_confirmed': True,
            'verification_plan_hash': run['verification_plan_hash']})

    def test_01_real_boundary_qualification(self):
        value = self.ok('/api/isolation/doctor', {})
        self.assertTrue(value['qualified'])
        self.assertEqual(len(value['checks']), 23)
        self.assertTrue(value['checks']['private_network_namespace'])
        self.assertIn(value['network_launcher'], (worker.BWRAP, worker.OFFLINE_NET))
        self.assertTrue(all(value['checks'].values()))

    def test_02_complete_custom_success_export_and_restart(self):
        run = self.execute(self.approve(self.prepared()))
        v = run['verification']
        self.assertEqual(v['status'], 'passed', v)
        self.assertTrue(v['regression_demonstrated'])
        self.assertEqual([r['passed'] for r in v['matrix']], [0, 3])
        self.assertEqual(v['verification_plan_hash'], run['verification_plan_hash'])
        exported = self.ok(self.route(run, 'export'))
        self.assertEqual(exported['verification_status'], 'passed_supplied_isolated_checks')
        self.assertTrue(exported['application_code_verified'])
        (ROOT / 'evidence/v1-6-custom-review.json').write_text(json.dumps(exported, indent=2), encoding='utf-8')
        self.stop_server(); self.start_server()
        self.assertEqual(self.ok('/api/runs/' + run['id'])['verification'], v)

    def test_03_incorrect_semantic_mapping_fails_real_application_checks(self):
        run = self.execute(self.approve(self.prepared(transform='identity')))
        self.assertEqual(run['verification']['status'], 'failed')
        self.assertFalse(self.ok(self.route(run, 'export'))['application_code_verified'])

    def test_04_missing_tests_empty_suite_and_skips_never_pass(self):
        for source in ('# no tests', 'import unittest\nclass T(unittest.TestCase):\n @unittest.skip("not ready")\n def test_skip(self): pass\n'):
            plan = {'files': [{'path': 'test_empty.py', 'content': source}], 'timeout_seconds': 5}
            run = self.execute(self.approve(self.prepared(plan)))
            self.assertEqual(run['verification']['status'], 'failed', run['verification'])

    def test_05_timeout_and_unbounded_output_stop_and_leave_server_usable(self):
        for source in ('while True: pass', 'import os\nwhile True: os.write(1, b"x" * 8192)'):
            plan = {'files': [{'path': 'test_limits.py', 'content': source}], 'timeout_seconds': 2}
            run = self.execute(self.approve(self.prepared(plan)))
            self.assertEqual(run['verification']['status'], 'failed')
            self.assertEqual(run['verification']['matrix'][1]['tests'], 0)
            self.assertEqual(self.ok('/api/status')['version'], '1.6.0')

    def test_06_custom_code_cannot_access_host_write_inputs_spawn_or_network(self):
        source = '''import unittest, os, socket, subprocess, client
from pathlib import Path
class Boundary(unittest.TestCase):
 def test_boundary(self):
  self.assertEqual(os.getuid(), 65534)
  self.assertFalse(Path('/mnt/c').exists())
  self.assertNotIn('MIGRATION_HOST_CANARY', os.environ)
  for operation in (lambda: Path('/source/client.py').write_text('changed'),
                    lambda: Path('/tests/escape.py').write_text('changed'),
                    lambda: socket.socket(), os.fork,
                    lambda: subprocess.run(['/usr/bin/true'])):
   with self.assertRaises(OSError): operation()
'''
        plan = {'files': [{'path': 'test_boundary.py', 'content': source}], 'timeout_seconds': 10}
        run = self.execute(self.approve(self.prepared(plan)))
        # The boundary probes must all succeed, but importing client alone
        # does not exercise the changed call and cannot verify this patch.
        verification = run['verification']
        self.assertEqual([r['status'] for r in verification['matrix']], ['passed', 'passed'])
        self.assertEqual(verification['status'], 'failed')
        self.assertTrue(verification['source_observation']['missing_call_lines'])
        self.assertFalse(verification['regression_demonstrated'])

    def test_07_changing_tests_revokes_approval_and_result_and_stale_requests_fail(self):
        before = self.approve(self.prepared())
        value = copy.deepcopy(EXAMPLE['plan'])
        value['files'][0]['content'] += '\n# Additional reviewed test revision\n'
        run = self.ok(self.route(before, 'verification-plan'), {'revision': before['revision'], 'plan': value, 'tests_reviewed': True})
        self.assertFalse(run['approved']); self.assertIsNone(run['verification'])
        self.assertNotEqual(before['verification_plan_hash'], run['verification_plan_hash'])
        self.rejected(self.route(before, 'verify-custom'), {'revision': before['revision'], 'execute_confirmed': True,
            'verification_plan_hash': before['verification_plan_hash']})
        self.rejected(self.route(run, 'approve'), {'revision': run['revision'], 'reviewed': True,
            'candidate_hash': run['candidate']['candidate_hash'], 'semantic_mapping_hash': run['candidate']['semantic_mapping_hash']})

    def test_08_execution_consent_plan_review_and_exact_hash_required(self):
        run = self.prepared()
        self.rejected(self.route(run, 'verification-plan'), {'revision': run['revision'], 'plan': EXAMPLE['plan']})
        run = self.approve(run)
        for body in ({'verification_plan_hash': run['verification_plan_hash']}, {'execute_confirmed': True, 'verification_plan_hash': 'wrong'}):
            self.rejected(self.route(run, 'verify-custom'), {'revision': run['revision'], **body})
        self.assertIsNone(self.ok('/api/runs/' + run['id'])['verification'])

    def test_09_test_plan_tampering_blocks_export(self):
        run = self.approve(self.prepared())
        self.stop_server()
        path = Path(self.temp.name) / (run['id'] + '.json')
        stored = json.loads(path.read_text(encoding='utf-8'))
        stored['verification_plan']['files'][0]['content'] += '\n# changed after review'
        path.write_text(json.dumps(stored), encoding='utf-8')
        self.start_server()
        self.rejected(self.route(run, 'export'), None)

    def test_10_passing_unrelated_tests_cannot_verify_application(self):
        plan = {'files': [{'path': 'test_unrelated.py', 'content': 'import unittest\nclass T(unittest.TestCase):\n def test_other(self): self.assertEqual(1 + 1, 2)\n'}], 'timeout_seconds': 10}
        run = self.execute(self.approve(self.prepared(plan)))
        self.assertEqual(run['verification']['matrix'][1]['status'], 'passed')
        self.assertEqual(run['verification']['status'], 'failed')
        self.assertFalse(run['verification']['application_code_executed'])
        self.assertFalse(run['verification']['source_observation']['all_changed_files_observed'])
        self.assertFalse(self.ok(self.route(run, 'export'))['application_code_verified'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
