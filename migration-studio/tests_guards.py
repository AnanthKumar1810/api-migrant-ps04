"""Independent negative controls for the expanded analysis and review gates."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine
from candidate_validation import protected_path, validate_candidate, ValidationError
from benchmarks.architecture_cases import cases


class GuardTests(unittest.TestCase):
    def case(self, name):
        return copy.deepcopy(next(c for c in cases() if c['id'] == name))

    def supported(self, inputs):
        return [f for f in engine.analyze(inputs)['findings'] if f['repair_supported']]

    def test_global_alias_is_not_local_provenance(self):
        inputs = self.case('local_json_alias')['input']
        inputs['files'][0]['content'] = inputs['files'][0]['content'].replace('    payload =', '    global payload\n    payload =')
        self.assertFalse(self.supported(inputs))

    def test_conditional_alias_cannot_dominate_call(self):
        inputs = self.case('local_json_alias')['input']
        inputs['files'][0]['content'] = inputs['files'][0]['content'].replace('    payload = {"user_id": user_id}', '    if user_id:\n        payload = {"user_id": user_id}')
        self.assertFalse(self.supported(inputs))

    def test_third_alias_hop_requires_manual_review(self):
        inputs = self.case('two_hop_alias')['input']
        inputs['files'][0]['content'] = inputs['files'][0]['content'].replace('    return httpx', '    third = body\n    return httpx').replace('json=body', 'json=third')
        self.assertFalse(self.supported(inputs))

    def test_alias_reused_after_call_is_not_rewritten(self):
        inputs = self.case('local_json_alias')['input']
        inputs['files'][0]['content'] = inputs['files'][0]['content'].replace('    return httpx', '    result = httpx') + '    return result, payload\n'
        self.assertFalse(self.supported(inputs))

    def test_test_path_patterns_are_protected(self):
        for path in ('tests/client.py', 'test/client.py', 'tests_py/consumer.py', 'tests_model.py', 'tests.py', 'conftest.py', 'client_test.py'):
            self.assertTrue(protected_path(path), path)
        self.assertFalse(protected_path('app/client.py'))

    def test_shadowed_base_url_cannot_establish_declared_origin(self):
        inputs = self.case('literal_json')['input']
        inputs['files'][0]['content'] = 'import httpx\nAPI_BASE = "https://api.example.test"\ndef create(user_id, API_BASE):\n    return httpx.post(f"{API_BASE}/customers", json={"user_id": user_id})\n'
        self.assertFalse(self.supported(inputs))

    def test_multiple_application_files_are_changed_but_tests_are_preserved(self):
        case = self.case('protected_tests_with_application')
        extra = copy.deepcopy(case['input']['files'][0])
        extra['path'] = 'service/another_client.py'
        case['input']['files'].append(extra)
        finding = self.supported(case['input'])[0]
        candidate = engine.build_candidate(case['input'], finding['id'])
        self.assertEqual(candidate['blast_radius']['files'], 2)
        self.assertEqual(candidate['files'][1], case['input']['files'][1])
        self.assertTrue(all(edit['finding_id'] == finding['id'] for edit in candidate['edits']))

    def test_required_header_is_visible_without_inventing_value(self):
        inputs = self.case('new_required_field_without_value')['input']
        operation = inputs['new_spec']['paths']['/customers']['post']
        operation['parameters'] = [{'name': 'X-Region', 'in': 'header', 'required': True,
                                    'description': 'Business region supplied by the tenant owner.', 'schema': {'type': 'string'}}]
        report = engine.analyze(inputs)
        finding = next(f for f in report['findings'] if f['kind'] == 'parameter_requirement_changed')
        self.assertFalse(finding['repair_supported'])
        self.assertEqual(finding['evidence']['new_parameter']['description'], operation['parameters'][0]['description'])

    def test_endpoint_conversion_requires_explicit_origins(self):
        inputs = self.case('unique_endpoint_method_transport')['input']
        inputs['new_spec'].pop('servers')
        self.assertFalse(self.supported(inputs))

    def test_endpoint_conversion_does_not_bundle_changed_response(self):
        inputs = self.case('unique_endpoint_method_transport')['input']
        inputs['new_spec']['paths']['/v2/orders/search']['post']['responses']['200']['content'] = {'application/json': {'schema': {'type': 'string'}}}
        self.assertFalse(self.supported(inputs))

    def test_endpoint_conversion_rejects_new_credentials(self):
        inputs = self.case('unique_endpoint_method_transport')['input']
        inputs['new_spec']['security'] = [{'bearer': []}]
        self.assertFalse(self.supported(inputs))

    def test_endpoint_conversion_rejects_unresolved_imported_function(self):
        inputs = self.case('unique_endpoint_method_transport')['input']
        inputs['files'][0]['content'] += '\nfrom httpx import get\ndef another(user_id):\n    return get("https://api.example.test/v1/orders", params={"user_id": user_id})\n'
        self.assertFalse(self.supported(inputs))

    def test_endpoint_conversion_rejects_server_path_prefix(self):
        inputs = self.case('unique_endpoint_method_transport')['input']
        inputs['new_spec']['servers'][0]['url'] += '/prefix'
        self.assertFalse(self.supported(inputs))

    def test_validator_rejects_silent_symbol_truncation(self):
        original = [{'path': 'client.py', 'content': 'def keep():\n    return 1\n\ndef other():\n    return 2\n'}]
        candidate = [{'path': 'client.py', 'content': 'def keep():\n    return 3\n'}]
        with self.assertRaisesRegex(ValidationError, 'function/class'):
            validate_candidate(original, candidate, [])

    def test_validator_rejects_cosmetic_and_empty_changes(self):
        original = [{'path': 'client.py', 'content': 'value = 1\n'}]
        for content in ('value = 1\n', 'value  =  1\n'):
            with self.assertRaises(ValidationError):
                validate_candidate(original, [{'path': 'client.py', 'content': content}], [])

    def test_compile_gate_detects_invalid_control_flow_without_execution(self):
        original = [{'path': 'client.py', 'content': 'return 1\n'}]
        with self.assertRaisesRegex(ValidationError, 'compile-only'):
            validate_candidate(original, [{'path': 'client.py', 'content': 'return 2\n'}], [])

    def test_test_edit_is_refused_even_with_declared_span(self):
        with self.assertRaisesRegex(ValidationError, 'protected'):
            validate_candidate([{'path': 'tests/test_client.py', 'content': 'assert False\n'}],
                               [{'path': 'tests/test_client.py', 'content': 'assert True\n'}], [])

    def test_extra_non_target_edit_is_rejected(self):
        case = self.case('literal_json')
        finding = self.supported(case['input'])[0]
        candidate = engine.build_candidate(case['input'], finding['id'])
        candidate['files'][0]['content'] += '\nprint("unrelated")\n'
        with self.assertRaisesRegex(ValidationError, 'outside the declared'):
            validate_candidate(case['input']['files'], candidate['files'], candidate['edits'])

    def test_unchanged_response_ref_does_not_hide_changed_schema(self):
        inputs = self.case('nested_response_and_unit_change')['input']
        for side in ('old_spec', 'new_spec'):
            response = inputs[side]['paths']['/customers']['post']['responses']['200']
            schema = response['content']['application/json']['schema']
            inputs[side]['components'] = {'schemas': {'Result': schema}}
            response['content']['application/json']['schema'] = {'$ref': '#/components/schemas/Result'}
        findings = engine.analyze(inputs)['findings']
        self.assertTrue(any(f['kind'] == 'response_changed' and not f['repair_supported'] for f in findings))


if __name__ == '__main__':
    unittest.main(verbosity=2)
