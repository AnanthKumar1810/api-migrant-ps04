"""Semantic mapping, non-executing JSON checks and registered-runner guards."""
import ast
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine
import response_mappings as semantic
import response_verification as registered


class SemanticTests(unittest.TestCase):
    def setUp(self):
        self.inputs = registered.sample()
        self.mapping = {'version': 1, 'old_path': '/total', 'new_path': '/billing/amount_cents',
                        'transform': 'divide_by_100', 'rationale': 'Confirmed integer cents; preserve the legacy major-unit float and service output.'}

    def finding(self):
        return next(f for f in engine.analyze(self.inputs)['findings'] if f['kind'] == 'response_changed')

    def candidate(self):
        return engine.build_candidate(self.inputs, self.finding()['id'], self.mapping)

    def test_explicit_mapping_changes_only_connected_read(self):
        original = copy.deepcopy(self.inputs)
        candidate = self.candidate()
        self.assertIn('return (data["billing"]["amount_cents"] / 100)', candidate['files'][0]['content'])
        self.assertEqual(candidate['files'][1], original['files'][1])
        self.assertEqual(candidate['blast_radius'], {'files': 1, 'call_sites': 1, 'edits': 1})
        self.assertEqual(self.inputs, original)
        self.assertEqual(candidate['edits'][0]['semantic_mapping_hash'], candidate['semantic_mapping_hash'])
        self.assertIn('/properties/amount_cents', candidate['edits'][0]['spec_sources']['new'])

    def test_response_change_does_not_auto_select_semantics(self):
        finding = self.finding()
        self.assertFalse(finding['repair_supported'])
        with self.assertRaises(engine.EngineError):
            engine.build_candidate(self.inputs, finding['id'])

    def test_missing_and_invented_paths_are_rejected(self):
        for key, value in [('old_path', ''), ('new_path', '/billing/missing')]:
            self.mapping[key] = value
            with self.assertRaises(engine.EngineError):
                self.candidate()

    def test_formulas_and_extra_executable_fields_are_rejected(self):
        for bad in ({**self.mapping, 'transform': '__import__("os")'}, {**self.mapping, 'transform': []}, {**self.mapping, 'python': 'print(1)'}):
            with self.assertRaises(engine.EngineError):
                engine.build_candidate(self.inputs, self.finding()['id'], bad)

    def test_mapping_version_and_rationale_are_bounded(self):
        for bad in ({**self.mapping, 'version': True}, {**self.mapping, 'version': 2},
                    {**self.mapping, 'rationale': ''}, {**self.mapping, 'rationale': 'x' * 1001}):
            with self.assertRaises(engine.EngineError):
                engine.build_candidate(self.inputs, self.finding()['id'], bad)

    def test_changed_mapping_hash_is_rejected(self):
        mapping = self.candidate()['semantic_mapping']
        mapping['rationale'] = 'Different decision'
        with self.assertRaisesRegex(engine.EngineError, 'snapshot'):
            engine.build_candidate(self.inputs, self.finding()['id'], mapping)

    def test_optional_fields_need_an_explicit_missing_value_policy(self):
        self.inputs['new_spec']['paths']['/invoice']['get']['responses']['200']['content']['application/json']['schema']['required'] = []
        with self.assertRaisesRegex(engine.EngineError, 'Optional'):
            self.candidate()

    def test_conversion_does_not_infer_rounding_or_constraints(self):
        self.inputs['new_spec']['paths']['/invoice']['get']['responses']['200']['content']['application/json']['schema']['properties']['billing']['properties']['amount_cents']['minimum'] = 0
        with self.assertRaisesRegex(engine.EngineError, 'constraints'):
            self.candidate()

    def test_wrong_provider_is_not_a_response_target(self):
        self.inputs['files'][0]['content'] = self.inputs['files'][0]['content'].replace('invoice.example.test', 'unrelated.example.test')
        with self.assertRaisesRegex(engine.EngineError, 'origin'):
            self.candidate()

    def test_unrelated_dictionary_is_preserved(self):
        self.inputs['files'][0]['content'] = self.inputs['files'][0]['content'].replace('    return data', '    cache = {"total": "unchanged"}\n    message = cache["total"]\n    return data')
        candidate = self.candidate()
        self.assertIn('message = cache["total"]', candidate['files'][0]['content'])
        self.assertEqual(candidate['blast_radius']['edits'], 1)

    def test_response_reassignment_escape_and_mutation_require_review(self):
        source = self.inputs['files'][0]['content']
        for added in ('    data = {}\n', '    observe(data)\n', '    data["extra"] = 1\n', '    def capture():\n        return data["total"]\n'):
            self.inputs['files'][0]['content'] = source.replace('    return data', added + '    return data')
            with self.assertRaises(engine.EngineError):
                self.candidate()

    def test_control_flow_response_reads_require_review(self):
        self.inputs['files'][0]['content'] = self.inputs['files'][0]['content'].replace('    return data["total"]', '    if customer_id:\n        return data["total"]')
        with self.assertRaises(engine.EngineError):
            self.candidate()

    def test_contract_field_names_are_inert_strings(self):
        weird = 'amount"]; print("not executable") #'
        schema = self.inputs['new_spec']['paths']['/invoice']['get']['responses']['200']['content']['application/json']['schema']['properties']['billing']
        schema['properties'][weird] = schema['properties'].pop('amount_cents')
        schema['required'] = [weird]
        self.mapping['new_path'] = '/billing/' + weird
        candidate = self.candidate()
        before_calls = sum(isinstance(n, ast.Call) for n in ast.walk(ast.parse(self.inputs['files'][0]['content'])))
        after_calls = sum(isinstance(n, ast.Call) for n in ast.walk(ast.parse(candidate['files'][0]['content'])))
        self.assertEqual(before_calls, after_calls)

    def test_data_checks_pass_without_running_supplied_python(self):
        self.inputs['files'][0]['content'] += '\nraise RuntimeError("UPLOADED_CODE_MUST_NOT_EXECUTE")\n'
        candidate = self.candidate()
        with patch('subprocess.run', side_effect=AssertionError('Source must not execute')):
            result = semantic.verify_examples(self.inputs, candidate, registered.example_cases())
        self.assertEqual(result['status'], 'data_passed')
        self.assertFalse(result['executed'])
        self.assertFalse(result['application_code_executed'])
        self.assertEqual([r['passed'] for r in result['matrix']], [6, 6])

    def test_data_checks_detect_wrong_units(self):
        self.mapping['transform'] = 'identity'
        result = semantic.verify_examples(self.inputs, self.candidate(), registered.example_cases())
        self.assertEqual(result['status'], 'data_failed')
        self.assertLess(result['matrix'][1]['passed'], 6)

    def test_data_checks_reject_bool_as_number_and_missing_path(self):
        examples = registered.example_cases()
        examples[0]['new_response']['billing']['amount_cents'] = True
        examples[1]['new_response'] = {'billing': {}}
        result = semantic.verify_examples(self.inputs, self.candidate(), examples)
        self.assertEqual(result['matrix'][1]['failed'], 2)

    def test_example_count_names_size_and_nonfinite_values_are_bounded(self):
        candidate = self.candidate()
        values = [[], registered.example_cases() * 4, registered.example_cases() * 2,
                  [{**registered.example_cases()[0], 'expected': float('nan')}],
                  [{**registered.example_cases()[0], 'name': 'x' * 101}],
                  [{**registered.example_cases()[0], 'old_response': {'total': 0, 'padding': 'x' * 64000}}]]
        for examples in values:
            with self.assertRaises(engine.EngineError):
                semantic.verify_examples(self.inputs, candidate, examples)

    def test_custom_source_never_enters_registered_runner(self):
        self.inputs['files'][0]['content'] += '\n# custom\n'
        candidate = self.candidate()
        with patch('subprocess.run', side_effect=AssertionError('Custom source must not execute')):
            result = engine.verify(self.inputs, candidate)
        self.assertFalse(result['executed'])

    def test_forged_candidate_is_rejected_before_execution(self):
        candidate = self.candidate()
        candidate['files'][1]['content'] += '\nprint("forged")\n'
        with patch('subprocess.run', side_effect=AssertionError('Forged source must not execute')):
            with self.assertRaises(engine.EngineError):
                engine.verify(self.inputs, candidate)

    def test_registered_two_file_behavior_and_junit_are_real(self):
        result = engine.verify(self.inputs, self.candidate())
        self.assertEqual(result['status'], 'passed', result)
        self.assertEqual([row['passed'] for row in result['matrix']], [6, 0, 6])
        self.assertTrue(all('<testsuite' in row['junit_xml'] for row in result['matrix']))
        self.assertTrue(all(len(row['request_log']) == 6 for row in result['matrix']))
        self.assertFalse(result['oracle']['editable_by_proposal'])

    def test_identity_mapping_preserves_a_string_without_numeric_conversion(self):
        self.inputs['files'] = self.inputs['files'][:1]
        old = self.inputs['old_spec']['paths']['/invoice']['get']['responses']['200']['content']['application/json']['schema']['properties']['total']
        new = self.inputs['new_spec']['paths']['/invoice']['get']['responses']['200']['content']['application/json']['schema']['properties']['billing']['properties']['amount_cents']
        old.update(type='string', description='Legacy external label.')
        new.update(type='string', description='Same external label, nested in the new response.')
        self.mapping.update(transform='identity', rationale='The label text is unchanged; only its object path moved.')
        candidate = self.candidate()
        self.assertIn('return data["billing"]["amount_cents"]', candidate['files'][0]['content'])
        result = semantic.verify_examples(self.inputs, candidate, [{'name': 'label', 'old_response': {'total': 'A-17'},
            'new_response': {'billing': {'amount_cents': 'A-17'}}, 'expected': 'A-17'}])
        self.assertEqual(result['status'], 'data_passed')

    def test_unchanged_identity_path_is_rejected_as_noop(self):
        self.inputs['new_spec'] = copy.deepcopy(self.inputs['old_spec'])
        self.inputs['new_spec']['paths']['/invoice']['get']['responses']['200']['description'] = 'Only the response description changed.'
        self.mapping.update(new_path='/total', transform='identity')
        with self.assertRaisesRegex(engine.EngineError, 'no semantic source change'):
            self.candidate()


if __name__ == '__main__':
    unittest.main(verbosity=2)
