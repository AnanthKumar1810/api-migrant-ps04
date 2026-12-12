"""Shared helper guardrails and real HTTP + qualified Linux migration workflow."""
import copy
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine
import test_workflow as existing

ROOT = Path(__file__).resolve().parent
EXAMPLE = json.loads((ROOT / 'fixtures/shared-helper-project.json').read_text())

class SharedPayloadTests(unittest.TestCase):
    def inputs(self): return copy.deepcopy(EXAMPLE['input'])
    def findings(self, inputs): return [f for f in engine.analyze(inputs)['findings'] if f['repair_supported']]
    def test_callsite_expansion_preserves_shared_definition_and_unrelated_code(self):
        inputs = self.inputs()
        candidate = engine.build_candidate(inputs, self.findings(inputs)[0]['id'])
        original = {f['path']: f['content'] for f in inputs['files']}
        changed = {f['path']: f['content'] for f in candidate['files']}
        self.assertEqual(original['payloads.py'], changed['payloads.py'])
        self.assertIn("json={'customer_display_name': name, 'amount': amount}", changed['client.py'])
        self.assertEqual(candidate['blast_radius']['files'], 1)
        self.assertEqual(candidate['edits'][0]['provenance']['helper_name'], 'build_payload')
    def test_same_module_helper_with_direct_http_call(self):
        inputs = self.inputs()
        helper = inputs['files'][1]['content']
        inputs['files'][0]['content'] = 'import httpx\n' + helper + '\ndef send(name, amount):\n return httpx.post("http://127.0.0.1:8765/invoices", json=build_payload(name, amount))\n'
        inputs['files'] = inputs['files'][:1]
        self.assertEqual(len(self.findings(inputs)), 1)
    def test_alias_import_is_bound_to_supplied_module(self):
        inputs = self.inputs()
        inputs['files'][0]['content'] = inputs['files'][0]['content'].replace('import build_payload', 'import build_payload as make_payload').replace('json=build_payload(', 'json=make_payload(')
        self.assertEqual(len(self.findings(inputs)), 1)
    def test_computed_decorated_mutated_or_ambiguous_helpers_refuse(self):
        variants = [
            'def build_payload(name, amount):\n return {"customer_name": name.upper(), "amount": amount}\n',
            'def build_payload(name, amount):\n p = {"customer_name": name, "amount": amount}\n return p\n',
            '@decorate\ndef build_payload(name, amount):\n return {"customer_name": name, "amount": amount}\n',
            'def build_payload(name, amount=3):\n return {"customer_name": name, "amount": amount}\n',
            'def build_payload(name, amount):\n return {"customer_name": name, "amount": amount, "again": name}\n',
            'def build_payload(name, amount):\n return {"customer_name": name}\n',
            'def build_payload(name, amount):\n return {"customer_name": name, "amount": amount}\nbuild_payload = replacement\n',
            'def build_payload(name, amount):\n return {"customer_name": name, "amount": amount}\nregister(build_payload)\n',
        ]
        for code in variants:
            with self.subTest(code=code):
                inputs = self.inputs(); inputs['files'][1]['content'] = code
                self.assertFalse(self.findings(inputs))
    def test_unsafe_call_sites_and_client_escape_refuse(self):
        variants = [('build_payload(name, amount)', 'build_payload(name.upper(), amount)'),
                    ('build_payload(name, amount)', 'build_payload(name=name, amount=amount)'),
                    ('from payloads import build_payload', 'from absent import build_payload'),
                    ('from payloads import build_payload', 'from payloads import *'),
                    ('json=build_payload', 'json=build_payload'),
                    ('        response =', '        observe(client)\n        response ='),
                    ('trust_env=False', 'transport=custom_transport'),
                    ('http://127.0.0.1:8765', 'http://other.example.test'),
                    ('http://127.0.0.1:8765', 'http://127.0.0.1:8765/prefix')]
        for old, new in variants:
            if old == new: continue
            with self.subTest(new=new):
                inputs = self.inputs(); inputs['files'][0]['content'] = inputs['files'][0]['content'].replace(old, new)
                self.assertFalse(self.findings(inputs))
    def test_new_key_collision_and_missing_helper_refuse(self):
        inputs = self.inputs(); inputs['files'][1]['content'] = inputs['files'][1]['content'].replace('"amount": amount}', '"amount": amount, "customer_display_name": "other"}')
        self.assertFalse(self.findings(inputs))
    def test_reflection_escape_shadowing_and_undeclared_instance_refuse(self):
        for extra in ('\nregister(build_payload)\n', '\nbuild_payload.__dict__["x"] = 1\n', '\ndef other(build_payload): return 1\n'):
            inputs = self.inputs(); inputs['files'][0]['content'] += extra
            self.assertFalse(self.findings(inputs))
        inputs = self.inputs(); inputs['old_spec'].pop('servers')
        self.assertFalse(self.findings(inputs))
        inputs = self.inputs(); inputs['files'] = inputs['files'][:1]
        self.assertFalse(self.findings(inputs))
    def test_analysis_never_imports_source(self):
        inputs = self.inputs(); inputs['files'][1]['content'] += '\nraise RuntimeError("NOT_EXECUTED_DURING_ANALYSIS")\n'
        self.assertTrue(self.findings(inputs))
    def test_input_order_independent_and_unicode_source_span(self):
        inputs = self.inputs(); inputs['files'].reverse()
        client = next(f for f in inputs['files'] if f['path'] == 'client.py')
        client['content'] = client['content'].replace('        response =', '        label = "✓"; response =')
        self.assertTrue(engine.build_candidate(inputs, self.findings(inputs)[0]['id'])['diff'])

class SharedWorkflowTests(unittest.TestCase):
    setUpClass = classmethod(existing.WorkflowTests.setUpClass.__func__)
    tearDownClass = classmethod(existing.WorkflowTests.tearDownClass.__func__)
    start_server = classmethod(existing.WorkflowTests.start_server.__func__)
    stop_server = classmethod(existing.WorkflowTests.stop_server.__func__)
    call = existing.WorkflowTests.call
    ok = existing.WorkflowTests.ok
    rejected = existing.WorkflowTests.rejected
    def test_complete_shared_helper_workflow(self):
        example = self.ok('/api/shared-helper-example')
        run = self.ok('/api/analyze', {'input': example['input']})
        prefix = '/api/runs/' + run['id']
        finding = next(f for f in run['analysis']['findings'] if f['repair_supported'])
        run = self.ok(prefix + '/candidate', {'revision': run['revision'], 'finding_id': finding['id'], 'mapping_confirmed': True})
        run = self.ok(prefix + '/verification-plan', {'revision': run['revision'], 'plan': example['plan'], 'tests_reviewed': True})
        run = self.ok(prefix + '/approve', {'revision': run['revision'], 'reviewed': True, 'candidate_hash': run['candidate']['candidate_hash'], 'verification_plan_hash': run['verification_plan_hash']})
        self.rejected(prefix + '/verify-custom', {'revision': run['revision'], 'verification_plan_hash': run['verification_plan_hash']})
        run = self.ok(prefix + '/verify-custom', {'revision': run['revision'], 'execute_confirmed': True, 'verification_plan_hash': run['verification_plan_hash']})
        self.assertEqual(run['verification']['status'], 'passed', run['verification'])
        self.assertEqual([r['passed'] for r in run['verification']['matrix']], [1, 4])
        self.assertTrue(run['verification']['regression_demonstrated'])
        original = {f['path']: f['content'] for f in run['input']['files']}
        candidate = {f['path']: f['content'] for f in run['candidate']['files']}
        self.assertEqual(original['payloads.py'], candidate['payloads.py'])
        exported = self.ok(prefix + '/export')
        self.assertEqual(exported['verification_status'], 'passed_supplied_isolated_checks')
        (ROOT / 'evidence/v1-6-shared-helper-review.json').write_text(json.dumps(exported, indent=2), encoding='utf-8')
        self.stop_server(); self.start_server()
        self.assertEqual(self.ok(prefix)['verification'], run['verification'])
        changed = copy.deepcopy(example['plan']); changed['files'][0]['content'] += '\n# revised tests\n'
        updated = self.ok(prefix + '/verification-plan', {'revision': run['revision'], 'plan': changed, 'tests_reviewed': True})
        self.assertFalse(updated['approved']); self.assertIsNone(updated['verification'])
        self.rejected(prefix + '/verify-custom', {'revision': run['revision'], 'execute_confirmed': True, 'verification_plan_hash': run['verification_plan_hash']})

if __name__ == '__main__': unittest.main(verbosity=2)
