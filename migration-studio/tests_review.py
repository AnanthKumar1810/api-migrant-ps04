"""Regression cases for the verification, import, diff and indexing review."""
import ast
import copy
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import engine
import isolated_verification as isolated
from isolation.outcomes import EvidenceResult
import response_verification
import server

ROOT = Path(__file__).resolve().parent


def build(value, mapping=None):
    finding = engine.analyze(value)['findings'][0]
    return engine.build_candidate(value, finding['id'], mapping)


def fixture_row(middle=False):
    cases = [{'name': 'create_customer:' + v, 'status': 'passed'} for v in engine.REQUEST_VALUES]
    if middle:
        for case in cases:
            case.update(status='failed', failure_kind='old_request_key')
    return dict(cases=cases, total=4, passed=0 if middle else 4,
                failed=4 if middle else 0, exit_code=int(middle))


class FixtureChecks(unittest.TestCase):
    def setUp(self):
        self.value = engine.sample_input()
        self.candidate = build(self.value)

    def compare(self, middle):
        with patch.object(engine, '_run_fixture', side_effect=[fixture_row(), middle, fixture_row()]):
            return engine.verify(self.value, self.candidate)['status']

    def test_timeout_and_invalid_output_are_not_contract_failures(self):
        for outcome in (subprocess.TimeoutExpired('fixture', 15),
                        subprocess.CompletedProcess([], 1, stdout='garbage', stderr='')):
            with self.subTest(outcome=outcome), patch.object(engine.subprocess, 'run') as run:
                if isinstance(outcome, Exception):
                    run.side_effect = outcome
                else:
                    run.return_value = outcome
                row = engine._run_fixture('middle', '', 'customer_id')
                self.assertEqual(row['cases'], [])
                self.assertEqual(row['failed'], 0)
                self.assertIn('error', row)
                self.assertEqual(self.compare(row), 'failed')
        self.assertEqual(self.compare(dict(fixture_row(True), cases=[], error='timeout', exit_code=-1)), 'failed')

    def test_incomplete_duplicate_unexpected_or_inconsistent_cases(self):
        self.assertEqual(self.compare(fixture_row(True)), 'passed')
        for change in [dict(exit_code=-1), dict(failed=0), dict(total=3), dict(error='failure')]:
            self.assertEqual(self.compare(dict(fixture_row(True), **change)), 'failed')
        for change in [dict(name='create_customer:customer-002'), dict(failure_kind='unexpected_error'),
                       dict(status='passed')]:
            row = fixture_row(True)
            row['cases'][0].update(change)
            self.assertEqual(self.compare(row), 'failed')

    def test_response_runner_rejects_six_unrelated_errors(self):
        names = [c['name'] for c in response_verification.example_cases()]
        good = dict(total=6, passed=6, failed=0, exit_code=0,
                    cases=[dict(name=name, status='passed') for name in names])
        bad = dict(total=6, passed=0, failed=6, exit_code=1,
                   cases=[dict(name=name, status='failed', failure_kind='unexpected_error') for name in names])
        self.assertFalse(engine._comparison_passed([good, bad, good], names, 'missing_total'))


class RegressionEvidence(unittest.TestCase):
    def setUp(self):
        fixture = json.loads((ROOT/'fixtures/shared-helper-project.json').read_text())
        self.value = fixture['input']
        self.candidate = build(self.value)
        self.plan = isolated.plan(fixture['plan'], self.value['files'])
        self.line = self.candidate['edits'][0]['call_line']
        self.good = dict(status='passed', tests=1, passed=1, failed=0, skipped=0,
                         expected_failures=0, unexpected_successes=0, discovery_errors=0,
                         assertion_failures=0, execution_errors=0, test_ids_sha256='same',
                         executed_source_files=['client.py'], executed_lines={'client.py': [self.line]})
        self.bad = dict(self.good, status='failed', passed=0, failed=1, assertion_failures=1,
                        assertion_sites=[[['client.py', self.line]]])

    def check(self, baseline):
        report = dict(matrix=[baseline, self.good], qualification={})
        with patch.object(isolated, 'invoke', return_value=report):
            v = isolated.verify(self.value, self.candidate, self.plan)
        self.assertEqual(v['status'], 'passed')
        return v['regression_demonstrated']

    def test_same_suite_must_fail_on_related_behavior(self):
        self.assertTrue(self.check(self.bad))
        self.assertFalse(self.check(self.good))
        for change in [dict(test_ids_sha256='different'), dict(tests=2, passed=1),
                       dict(assertion_sites=[[['other.py', 9]]]), dict(assertion_sites=[]),
                       dict(assertion_failures=0, execution_errors=1),
                       dict(assertion_failures=0, discovery_errors=1),
                       dict(assertion_failures=0, skipped=1, failed=0),
                       dict(expected_failures=1), dict(unexpected_successes=1)]:
            with self.subTest(change=change):
                self.assertFalse(self.check(dict(self.bad, **change)))

    def test_missing_key_must_match_the_mapped_read(self):
        candidate = dict(semantic_mapping={'old_path': '/total'},
                         edits=[dict(kind='explicit_response_mapping', path='client.py', line=11)])
        for path, line, key, expected in [('client.py', 11, 'total', True),
                                         ('other.py', 11, 'total', False),
                                         ('client.py', 10, 'total', False),
                                         ('client.py', 11, 'wrong', False)]:
            baseline = dict(self.bad, assertion_failures=0, execution_errors=1,
                            failed_reads=[[path, line, key]])
            self.assertEqual(isolated._demonstrated(baseline, self.good, candidate, set()), expected)

    def test_only_failing_test_observations_count(self):
        # Trusted local unittest callbacks exercise the reporting layer without
        # importing any submitted code or claiming an isolation qualification.
        line = self.line
        class Checks(unittest.TestCase):
            def test_related(self):
                result.observe('client.py', line)
                self.fail('wrong request key')

            def test_unrelated(self):
                self.fail('unrelated failure')

        stream = io.StringIO()
        runner = unittest.TextTestRunner(stream=stream, resultclass=EvidenceResult)
        result = runner._makeResult()
        Checks('test_related').run(result)
        summary = result.summary()
        self.good['test_ids_sha256'] = summary['test_ids_sha256']
        self.assertTrue(self.check(summary))
        Checks('test_unrelated').run(result)
        summary = result.summary()
        self.good.update(test_ids_sha256=summary['test_ids_sha256'], tests=2, passed=2)
        self.assertFalse(self.check(summary))

    def test_unittest_events_are_counted_separately(self):
        class KnownCases(unittest.TestCase):
            def test_pass(self):
                pass

            def test_failure(self):
                self.fail('expected failure for this test')

            def test_error(self):
                raise ValueError('error for this test')

            @unittest.skip('not run')
            def test_skipped(self):
                pass

        suite = unittest.defaultTestLoader.loadTestsFromTestCase(KnownCases)
        result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=EvidenceResult).run(suite)
        data = result.summary()
        self.assertEqual([data[k] for k in ('tests', 'passed', 'assertion_failures', 'execution_errors',
                                            'discovery_errors', 'skipped')], [4, 1, 1, 1, 0, 1])
        missing = unittest.TestLoader().loadTestsFromName('missing_studio_test_module_42')
        result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=EvidenceResult).run(missing)
        self.assertEqual(result.summary()['discovery_errors'], 1)
        self.assertEqual(result.summary()['execution_errors'], 0)


class ContractAndSourceChecks(unittest.TestCase):
    def test_duplicate_keys_nested_and_escaped(self):
        for side in ('old_spec', 'new_spec'):
            with self.assertRaisesRegex(ValueError, side + ': Duplicate'):
                server.analysis_input({side + '_json': r'{"schema":{"id":1,"\u0069d":2}}'})
            with self.assertRaisesRegex(ValueError, side + ':'):
                server.analysis_input({side: {}, side + '_json': '{}'})
        sample = engine.sample_input()
        self.assertEqual(server.analysis_input(sample), sample)
        raw = {k + '_json' if k.endswith('_spec') else k:
               json.dumps(v) if k.endswith('_spec') else v for k,v in sample.items()}
        self.assertEqual(server.analysis_input(raw), sample)

    def test_optional_body_becomes_required_without_property_changes(self):
        value = engine.sample_input()
        value['new_spec'] = copy.deepcopy(value['old_spec'])
        del value['old_spec']['paths']['/customers']['post']['requestBody']['required']
        findings = engine.analyze(value)['findings']
        self.assertEqual([(f['kind'], f['repair_supported']) for f in findings],
                         [('body_requirement_changed', False)])

    def test_one_parse_and_one_binding_scan_per_file_per_analysis(self):
        value = engine.sample_input()
        old = value['old_spec']['paths']
        props = old['/customers']['post']['requestBody']['content']['application/json']['schema']['properties']
        props.update({f'x{i}': {'type':'string'} for i in range(15)})
        for side in ('old_spec','new_spec'):
            paths = value[side]['paths']
            paths['/more'] = copy.deepcopy(paths['/customers'])
        with patch.object(ast, 'parse', wraps=ast.parse) as parse, patch.object(engine, '_Bindings', wraps=engine._Bindings) as bindings:
            result = engine.analyze(value)
            self.assertEqual(parse.call_count, 1)
            self.assertEqual(bindings.call_count, 1)
        self.assertEqual(result['summary']['candidate_call_sites'], 1)
        value['files'][0]['content'] = 'pass'
        self.assertEqual(engine.analyze(value)['summary']['candidate_call_sites'], 0)

    def test_helper_reuses_validated_trees(self):
        value = json.loads((ROOT/'fixtures/shared-helper-project.json').read_text())['input']
        with patch.object(ast, 'parse', wraps=ast.parse) as parse:
            self.assertTrue(engine.analyze(value)['findings'][0]['repair_supported'])
            self.assertEqual(parse.call_count, len(value['files']))

    def test_patches_apply_byte_for_byte(self):
        request = engine.sample_input()
        request['files'][0]['content'] = 'import httpx\nhttpx.post("https://api.example.test/customers", json={"user_id":"abc"})'
        mapping = dict(version=1, old_path='/total', new_path='/billing/amount_cents',
                       transform='divide_by_100', rationale='Preserve legacy unit.')
        response = response_verification.sample()
        response['files'][0]['content'] = response['files'][0]['content'].rstrip('\n')
        context = copy.deepcopy(request)
        context['files'][0]['content'] += '\n# unchanged final line'
        transport = json.loads((ROOT/'examples/unique-endpoint-method-transport.json').read_text())
        transport['files'][0]['content'] = transport['files'][0]['content'].rstrip('\n')
        for value, rule in [(request, None), (context, None), (response, mapping), (transport, None)]:
            candidate = build(value, rule)
            self.assertIn('No newline at end of file', candidate['diff'])
            with tempfile.TemporaryDirectory() as folder:
                for f in value['files']:
                    Path(folder, f['path']).write_bytes(f['content'].encode())
                subprocess.run(['git', 'apply', '-'], input=candidate['diff'].encode(), cwd=folder, check=True)
                for f in candidate['files']:
                    self.assertEqual(Path(folder, f['path']).read_bytes(), f['content'].encode())
