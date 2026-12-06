"""Real local integration tests; sandbox unavailability is a failure, never a skip."""
from __future__ import annotations
import copy
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from api_migration.contracts import validate, assess, load_config, SCHEMAS
from api_migration.controller import (baseline, doctor, verify_export, validate_lock,
                                     observe_result, job_defaults, recover_runs)
from api_migration.jsonio import ContractError, loads, read_json, atomic_json, digest, canonical
from api_migration.snapshot import snapshot, inventory, tree_digest, read_beneath
from api_migration.sandbox import execute, command
from api_migration.storage import Store

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / 'examples/invoice-repo'
ASSET = ROOT / 'src/api_migration/data/invoice'


def remove_test_tree(root):
    # Read-only snapshots require writable parent directories for removal.
    # Change only real directories under this test's own temporary root.
    root = Path(root)
    for directory, folders, files in os.walk(root, followlinks=False):
        os.chmod(directory, 0o700)
    shutil.rmtree(root)


class Contracts(unittest.TestCase):
    def test_duplicate_json_key_rejected(self):
        with self.assertRaises(ContractError):
            loads('{"enabled":true,"enabled":false}')

    def test_nonfinite_json_rejected(self):
        for value in ('NaN', 'Infinity', '-Infinity'):
            with self.subTest(value=value), self.assertRaises(ContractError):
                loads('{"x":' + value + '}')

    def test_strict_schema_types_unknown_fields(self):
        c = read_json(EXAMPLE / 'api-migration.json')
        for value in ('false', 0):
            broken = copy.deepcopy(c)
            broken['repair']['enabled'] = value
            with self.assertRaises(ContractError):
                validate(broken, 'project')
        c['execution']['unsafe_fallback'] = True
        with self.assertRaises(ContractError):
            validate(c, 'project')

    def test_packaged_schemas_do_not_drift(self):
        for path in (ROOT / 'schemas').glob('*.json'):
            self.assertEqual(path.read_bytes(), (SCHEMAS / path.name).read_bytes())

    def test_python_port_matches_javascript_reference(self):
        vectors = loads(subprocess.check_output(['node', str(ROOT / 'tests/export-policy-vectors.cjs')]).decode())
        self.assertEqual(len(vectors), 29)
        for row in vectors:
            with self.subTest(name=row['name']):
                self.assertEqual(assess(row['b'], row['c'], row['m'])['outcome'], row['expected'])
                self.assertEqual(sorted(assess(row['b'], row['c'], row['m'])['reason_codes']), sorted(row['reference']['reason_codes']))

    def test_valid_project_loads(self):
        self.assertFalse(load_config(EXAMPLE / 'api-migration.json')['model']['enabled'])


class Snapshots(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.repo = self.base / 'repo'
        (self.repo / 'src').mkdir(parents=True)
        (self.repo / 'src/client.py').write_bytes(b'x = 1\r\n')
        self.config = read_json(EXAMPLE / 'api-migration.json')

    def tearDown(self):
        remove_test_tree(self.base)
        self.temp.cleanup()

    def test_snapshot_hashes_exact_bytes_and_is_repeatable(self):
        first = snapshot(self.repo, self.base / 'one', self.config)
        second = snapshot(self.repo, self.base / 'two', self.config)
        self.assertEqual(first, second)
        self.assertEqual((self.base / 'one/src/client.py').read_bytes(), b'x = 1\r\n')
        (self.repo / 'src/client.py').write_bytes(b'x = 1\n')
        self.assertNotEqual(first['source_hash'], snapshot(self.repo, self.base / 'three', self.config)['source_hash'])

    def test_symlink_file_rejected(self):
        (self.repo / 'src/link').symlink_to('/etc/passwd')
        with self.assertRaises(ContractError):
            inventory(self.repo)

    def test_symlink_directory_rejected(self):
        (self.repo / 'src/linkdir').symlink_to('/tmp', target_is_directory=True)
        with self.assertRaises(ContractError):
            inventory(self.repo)

    def test_hardlink_rejected(self):
        os.link(self.repo / 'src/client.py', self.repo / 'src/alias.py')
        with self.assertRaises(ContractError):
            inventory(self.repo)

    def test_special_file_rejected_without_blocking(self):
        os.mkfifo(self.repo / 'src/pipe')
        with self.assertRaises(ContractError):
            inventory(self.repo)

    def test_parent_traversal_and_absolute_paths_rejected(self):
        for relative in ('../outside', '/etc/passwd', 'src/../client.py', 'C:/private', 'src\\client.py'):
            with self.subTest(relative=relative), self.assertRaises(ContractError):
                read_beneath(self.repo, relative)

    def test_component_symlink_read_rejected(self):
        (self.repo / 'elsewhere').symlink_to('/etc', target_is_directory=True)
        with self.assertRaises(OSError):
            read_beneath(self.repo, 'elsewhere/passwd')

    def test_secret_and_cache_files_excluded(self):
        (self.repo / '.env').write_text('not-a-real-secret')
        (self.repo / 'private.pem').write_text('not-a-key')
        (self.repo / '__pycache__').mkdir()
        (self.repo / '__pycache__/a.pyc').write_bytes(b'x')
        self.assertEqual([name for name, _ in inventory(self.repo)], ['src/client.py'])

    def test_snapshot_destination_inside_repo_rejected(self):
        with self.assertRaises(ContractError):
            snapshot(self.repo, self.repo / 'copy', self.config)

    def test_source_size_limit(self):
        self.config['repository']['max_source_bytes'] = 1
        with self.assertRaises(ContractError):
            snapshot(self.repo, self.base / 'copy', self.config)

    def test_file_mutation_during_read_rejected(self):
        original = os.read
        changed = False
        def mutate(fd, count):
            nonlocal changed
            data = original(fd, count)
            if not changed:
                changed = True
                with (self.repo / 'src/client.py').open('ab') as stream:
                    stream.write(b'changed')
            return data
        with patch('api_migration.snapshot.os.read', side_effect=mutate), self.assertRaises(ContractError):
            read_beneath(self.repo, 'src/client.py')


class ResultHandling(unittest.TestCase):
    def setUp(self):
        self.fixture = read_json(ASSET / 'cases.json')
        self.config = read_json(EXAMPLE / 'api-migration.json')

    def test_printed_success_is_not_test_evidence(self):
        raw = {'kind': 'project_observation', 'fixture_ready': True, 'returncode': 0, 'stdout': '{"passed":true}'}
        with self.assertRaises(ContractError):
            observe_result(raw, self.config['verification']['checks'][0], self.fixture)

    def test_behavior_is_compared_independently(self):
        rows = [{'id': c['id'], 'returncode': 0, 'stdout': json.dumps(c['expected'])} for c in self.fixture['cases']]
        rows[1]['stdout'] = rows[0]['stdout']  # hard-coded first invoice ID
        raw = {'kind': 'behavior_observation', 'fixture_ready': True, 'cases': rows}
        result = observe_result(raw, self.config['verification']['checks'][1], self.fixture)
        self.assertEqual([r['status'] for r in result], ['passed', 'failed', 'passed'])

    def test_missing_fixture_readiness_rejected(self):
        with self.assertRaises(ContractError):
            observe_result({'fixture_ready': False}, self.config['verification']['checks'][0], self.fixture)

    def test_header_and_json_credentials_redacted(self):
        from api_migration.controller import _redact
        data = b'Authorization: Bearer fake-header\n{"api_key": "fake-json", "password": "fake-password"}\n'
        result = _redact(data)
        for secret in (b'fake-header', b'fake-json', b'fake-password'):
            self.assertNotIn(secret, result)

    def test_lock_tampering_and_remote_requirement_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory) / 'repo'
            shutil.copytree(EXAMPLE, repo)
            wheel = next((repo / 'wheelhouse').glob('*.whl'))
            wheel.write_bytes(wheel.read_bytes() + b'tampered')
            with self.assertRaises(ContractError):
                validate_lock(repo)
            (repo / 'requirements.lock').write_text('https://example.com/package.whl\n')
            with self.assertRaises(ContractError):
                validate_lock(repo)


class NativeSandbox(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.source = self.base / 'source'
        (self.source / 'src/integrations/invoices').mkdir(parents=True)
        self.prepared = self.base / 'prepared'
        self.prepared.mkdir()
        self.config = read_json(EXAMPLE / 'api-migration.json')

    def tearDown(self):
        self.temp.cleanup()

    def run_case(self, body, timeout=4, cancel=None, memory=256, log_limit=8192):
        (self.source / 'src/integrations/invoices/client.py').write_text(body)
        job = {**job_defaults(self.config), 'api_version': 'old', 'check_kind': 'behavior',
               'timeout_seconds': 3, 'memory_mib': memory, 'max_log_bytes': log_limit,
               'cases': [{'id': 'probe-case', 'input': {'customer':'Alice','amount':10}}]}
        atomic_json(self.base / 'job.json', job)
        argv = command(self.source, ASSET, self.prepared, None, 'check', self.base / 'job.json', os.getpid())
        return execute(argv, timeout=timeout, log_limit=log_limit, cancel=cancel)

    def test_actual_nine_isolation_probes(self):
        os.environ['PHASE2_SECRET_SENTINEL'] = 'must-not-leak'
        try:
            result = doctor(self.config)
        finally:
            del os.environ['PHASE2_SECRET_SENTINEL']
        self.assertTrue(result['ready'], result)
        self.assertEqual(len(result['probe']['checks']), 9)

    def test_no_unsafe_fallback_when_sandbox_missing(self):
        with patch('api_migration.sandbox.shutil.which', return_value=None), self.assertRaises(ContractError):
            command(self.source, ASSET, self.prepared, None, 'check', self.base / 'job.json', os.getpid())

    def test_timeout_kills_namespace_process_group(self):
        result = self.run_case('import time\ntime.sleep(60)\n', timeout=0.3)
        self.assertEqual(result.status, 'timed_out')
        with self.assertRaises(ProcessLookupError):
            os.kill(result.pid, 0)

    def test_cancel_kills_namespace_process_group(self):
        result = self.run_case('import time\ntime.sleep(60)\n', cancel=lambda: True)
        self.assertEqual(result.status, 'cancelled')
        with self.assertRaises(ProcessLookupError):
            os.kill(result.pid, 0)

    def test_output_flood_is_bounded(self):
        result = self.run_case('while True: print("X"*4096, flush=True)\n', timeout=4, log_limit=8192)
        self.assertNotEqual(result.returncode, 0)
        self.assertLessEqual(len(result.stdout), 8192)
        self.assertLessEqual(len(result.stderr), 8192)

    def test_memory_allocation_is_limited(self):
        result = self.run_case('x=bytearray(512*1024*1024)\n', memory=128)
        raw = loads(result.stdout.decode())
        self.assertNotEqual(raw['cases'][0]['returncode'], 0)
        self.assertIn('MemoryError', raw['cases'][0]['stderr'])


class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.base = Path(cls.temp.name)
        cls.repo = cls.base / 'repo'
        shutil.copytree(EXAMPLE, cls.repo)
        cls.result = baseline(cls.repo, cls.base / 'store')
        cls.directory = Path(cls.result['directory'])

    @classmethod
    def tearDownClass(cls):
        remove_test_tree(cls.base)
        cls.temp.cleanup()

    def test_real_old_new_regression(self):
        self.assertEqual(self.result['outcome'], 'NEEDS_REVIEW', self.result)
        checks = self.result['checks']
        self.assertEqual([r['status'] for r in checks], ['passed','passed','passed','failed'])
        self.assertEqual(checks[-1]['counts'], {'collected':3,'passed':1,'failed':2,'skipped':0})

    def test_bundle_validates_and_does_not_claim_repair(self):
        bundle = read_json(self.directory / 'evidence-bundle.json')
        validate(bundle, 'evidence-bundle')
        self.assertIsNone(bundle['candidate'])
        self.assertIsNone(bundle['approval'])
        self.assertEqual(bundle['run']['evidence_origin'], 'executed')
        self.assertNotEqual(bundle['report']['outcome'], 'VERIFIED_PATCH')

    def test_original_and_snapshot_unchanged(self):
        self.assertTrue(all(read_json(self.directory / 'integrity.json').values()))
        self.assertEqual(tree_digest(inventory(self.repo)),tree_digest(inventory(self.directory / 'original')))

    def test_export_integrity_and_tampering(self):
        self.assertTrue(verify_export(self.directory)['valid'])
        path = self.directory / 'REPORT.md'
        original = path.read_bytes()
        try:
            path.write_bytes(original + b'tampered')
            with self.assertRaises(ContractError):
                verify_export(self.directory)
        finally:
            path.write_bytes(original)

    def test_unindexed_hidden_file_rejected(self):
        path = self.directory / '.env'
        try:
            path.write_text('unexpected')
            with self.assertRaises(ContractError):
                verify_export(self.directory)
        finally:
            path.unlink()

    def test_offline_preparation_used_hash_locked_dependency(self):
        env = read_json(self.directory / 'environment.json')
        self.assertEqual(len(env['prepared_tree_hash']),64)
        self.assertTrue((self.directory / 'prepared/invoice_codec/__init__.py').is_file())
        self.assertIn('Successfully installed', (self.directory / 'preparation.log').read_text())

    def test_second_fresh_run_has_identical_context(self):
        other = baseline(self.repo, self.base / 'second-store')
        first = read_json(self.directory / 'evidence-bundle.json')
        second = read_json(Path(other['directory']) / 'evidence-bundle.json')
        self.assertEqual(first['run']['context'], second['run']['context'])
        self.assertEqual(other['outcome'], self.result['outcome'])


class Journal(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.temp.name)/'store')
    def tearDown(self):
        self.store.close()
        self.temp.cleanup()
    def test_single_worker_lease(self):
        second=Store(self.store.root)
        try:
            with self.store.worker_lease():
                with self.assertRaises(ContractError), second.worker_lease():
                    pass
        finally:
            second.close()
    def test_cancellation_is_persisted(self):
        self.store.create('run-example')
        self.assertTrue(self.store.cancel('run-example'))
        self.assertTrue(self.store.cancelled('run-example'))
        self.store.finish('run-example','CANCELLED')
        self.assertFalse(self.store.cancel('run-example'))
    def test_recovery_preserves_partial_artifacts(self):
        self.store.create('run-example')
        directory=self.store.root/'run-example'
        directory.mkdir()
        (directory/'partial.log').write_text('partial observation')
        with self.store.db:
            self.store.db.execute('UPDATE runs SET owner_pid=?,owner_start=?',(99999999,'unreachable'))
        self.assertEqual(recover_runs(self.store),['run-example'])
        self.assertEqual(self.store.status('run-example')['outcome'],'VERIFICATION_INCOMPLETE')
        self.assertEqual((directory/'partial.log').read_text(),'partial observation')
        self.assertTrue(verify_export(directory)['valid'])


class LiveRecovery(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.repo = self.base / 'repo'
        self.store_root = self.base / 'store'
        shutil.copytree(EXAMPLE, self.repo)
        (self.repo / 'src/integrations/invoices/client.py').write_text('import time\ntime.sleep(60)\n')
        config = read_json(self.repo / 'api-migration.json')
        for check in config['verification']['checks']:
            check['timeout_seconds'] = 30
        atomic_json(self.repo / 'api-migration.json', config)
        self.process = subprocess.Popen([sys.executable, '-m', 'api_migration', 'baseline', '--repo', str(self.repo), '--store', str(self.store_root)],
                                        env={**os.environ, 'PYTHONPATH': str(ROOT/'src')}, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            progress = list(self.store_root.glob('run-*/progress.json')) if self.store_root.exists() else []
            if progress:
                bundle = read_json(progress[0])
                if bundle['checks'] and bundle['checks'][0]['phase'] == 'old_baseline':
                    self.run_id = bundle['run']['id']
                    store = Store(self.store_root)
                    try:
                        self.worker_pid = store.status(self.run_id)['worker_pid']
                    finally:
                        store.close()
                    # Allow the next sandbox's parent-death handler to initialize.
                    time.sleep(0.15)
                    return
            if self.process.poll() is not None:
                raise AssertionError(self.process.communicate())
            time.sleep(0.05)
        raise AssertionError('No real worker progress within readiness budget')

    def tearDown(self):
        if self.process.poll() is None:
            self.process.kill()
        self.process.communicate(timeout=5)
        remove_test_tree(self.base)
        self.temp.cleanup()

    def test_live_cancellation_finishes_and_keeps_evidence(self):
        store = Store(self.store_root)
        try:
            self.assertTrue(store.cancel(self.run_id))
        finally:
            store.close()
        output, errors = self.process.communicate(timeout=8)
        self.assertEqual(self.process.returncode, 130, errors.decode())
        self.assertEqual(loads(output.decode())['outcome'], 'CANCELLED')
        self.assertTrue(verify_export(self.store_root/self.run_id)['valid'])

    def test_killed_controller_recovers_partial_run_without_resuming(self):
        self.process.kill()
        self.process.communicate(timeout=5)
        store = Store(self.store_root)
        try:
            self.assertEqual(recover_runs(store), [self.run_id])
            self.assertEqual(store.status(self.run_id)['outcome'], 'VERIFICATION_INCOMPLETE')
            self.assertEqual(store.status(self.run_id)['error_code'], 'OWNER_LOST')
        finally:
            store.close()
        self.assertTrue((self.store_root/self.run_id/'progress.json').is_file())
        self.assertTrue(verify_export(self.store_root/self.run_id)['valid'])


if __name__ == '__main__':
    unittest.main()
