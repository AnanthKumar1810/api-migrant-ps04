"""Read-only impact analysis tests; consumer modules are never imported."""
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from api_migration.contract_diff import compare, Document, pointer
from api_migration.source_analysis import Analyzer
from api_migration.analysis import analyze, collect
from api_migration.jsonio import ContractError, loads
from api_migration.contracts import validate

EXAMPLE = ROOT/'examples/analysis-invoice-repo'
OLD = json.loads((EXAMPLE/'contracts/old.json').read_text())
NEW = json.loads((EXAMPLE/'contracts/new.json').read_text())


def trace(source, others=None, depth=3):
    diff, old, _ = compare(OLD, NEW)
    return Analyzer({'src/app.py':source, **(others or {})}, old.operations, diff['changes'], depth).run()


class ComparisonTests(unittest.TestCase):
    def test_change_types_and_proposals(self):
        result,_,_ = compare(OLD,NEW)
        self.assertEqual({v['kind'] for v in result['changes']},
            {'endpoint_path_changed','request_field_removed','request_field_added','response_field_removed','response_field_added'})
        self.assertEqual(len(result['mapping_candidates']),2)
        self.assertTrue(all(v['status']=='proposed' for v in result['mapping_candidates']))

    def test_identical_has_no_differences(self):
        self.assertFalse(compare(OLD,copy.deepcopy(OLD))[0]['changes'])

    def test_renamed_endpoint_requires_operation_id(self):
        new=copy.deepcopy(NEW); del new['paths']['/billing/invoices']['post']['operationId']
        self.assertEqual({c['kind'] for c in compare(OLD,new)[0]['changes']},{'operation_removed','operation_added'})

    def test_required_added_field_is_potentially_breaking(self):
        changes=compare(OLD,NEW)[0]['changes']
        self.assertTrue(next(c for c in changes if c['kind']=='request_field_added')['potentially_breaking'])

    def test_external_and_missing_refs_rejected(self):
        for ref in ['https://evil.test/schema','#/components/schemas/Absent']:
            old=copy.deepcopy(OLD); old['components']={'schemas':{'Bad':{'$ref':ref}}}
            with self.assertRaises(ContractError):Document(old,'old')

    def test_escaped_reference_points_to_real_fields(self):
        old=copy.deepcopy(OLD)
        schema=old['paths']['/invoices']['post']['requestBody']['content']['application/json']['schema']
        old['components']={'schemas':{'A/B~C':copy.deepcopy(schema)}}
        old['paths']['/invoices']['post']['requestBody']['content']['application/json']['schema']={'$ref':'#/components/schemas/A~1B~0C'}
        op=next(iter(Document(old,'old').operations.values()))
        self.assertEqual(op.request[('customer_name',)]['pointer'],'/components/schemas/A~1B~0C/properties/customer_name')

    def test_request_body_reference_pointer(self):
        old=copy.deepcopy(OLD);op=old['paths']['/invoices']['post']
        old['components']={'requestBodies':{'Body':op['requestBody']}}
        op['requestBody']={'$ref':'#/components/requestBodies/Body'}
        field=next(iter(Document(old,'old').operations.values())).request[('customer_name',)]
        self.assertTrue(field['pointer'].startswith('/components/requestBodies/Body/'))

    def test_recursive_reference_reports_gap(self):
        old=copy.deepcopy(OLD);schema=old['paths']['/invoices']['post']['requestBody']['content']['application/json']['schema']
        old['components']={'schemas':{'Node':{'type':'object','properties':{'next':{'$ref':'#/components/schemas/Node'}}}}}
        schema['properties']['tree']={'$ref':'#/components/schemas/Node'}
        self.assertIn('RECURSIVE_REFERENCE',{i['code'] for i in compare(old,old)[0]['contract_issues']})

    def test_composition_reports_gap(self):
        old=copy.deepcopy(OLD);old['paths']['/invoices']['post']['requestBody']['content']['application/json']['schema']['allOf']=[]
        self.assertIn('UNSUPPORTED_SCHEMA_COMPOSITION',{i['code'] for i in compare(old,old)[0]['contract_issues']})

    def test_nullable_equivalence(self):
        old=copy.deepcopy(OLD);new=copy.deepcopy(OLD);new['openapi']='3.1.0'
        a=old['paths']['/invoices']['post']['requestBody']['content']['application/json']['schema']['properties']['customer_name']
        b=new['paths']['/invoices']['post']['requestBody']['content']['application/json']['schema']['properties']['customer_name']
        a['nullable']=True;b['type']=['string','null']
        self.assertFalse(compare(old,new)[0]['changes'])

    def test_reverse_mapping_ambiguity(self):
        old=copy.deepcopy(OLD)
        old['paths']['/invoices']['post']['requestBody']['content']['application/json']['schema']['properties']['other_name']={'type':'string'}
        mappings=[m for m in compare(old,NEW)[0]['mapping_candidates'] if m['kind']=='request_field']
        self.assertTrue(all(m['ambiguous'] for m in mappings))

    def test_duplicate_operation_id_rejected(self):
        old=copy.deepcopy(OLD);old['paths']['/other']=copy.deepcopy(old['paths']['/invoices'])
        with self.assertRaises(ContractError):Document(old,'old')

    def test_root_body_requirement_reports_review_change(self):
        new=copy.deepcopy(OLD);new['paths']['/invoices']['post']['requestBody']['required']=False
        self.assertIn('operation_metadata_changed',{c['kind'] for c in compare(OLD,new)[0]['changes']})

    def test_array_root_reports_gap(self):
        old=copy.deepcopy(OLD)
        old['paths']['/invoices']['post']['requestBody']['content']['application/json']['schema']={'type':'array','items':{'type':'string'}}
        self.assertIn('ARRAY_ITEM_DATAFLOW_NOT_SUPPORTED',{i['code'] for i in compare(old,old)[0]['contract_issues']})

    def test_scalar_component_reference_is_supported(self):
        old=copy.deepcopy(OLD);old['components']={'schemas':{'Name':{'type':'string'}}}
        old['paths']['/invoices']['post']['requestBody']['content']['application/json']['schema']['properties']['customer_name']={'$ref':'#/components/schemas/Name'}
        self.assertFalse(compare(old,old)[0]['contract_issues'])


class SourceTests(unittest.TestCase):
    def test_alias_request_and_response(self):
        result=trace('from requests import post as send\ndef run():\n r=send("https://billing.example.test/v1/invoices", json={"customer_name":"A"})\n return r.json()["id"]\n')
        self.assertEqual({u['kind'] for u in result['usages']},{'endpoint','request_field','request_shape','response_field'})
        self.assertTrue(all(u['certainty']=='confirmed' for u in result['usages'] if u['kind']!='request_shape'))

    def test_unrelated_dictionary_not_reported(self):
        result=trace('def run():\n return {"customer_name":"A", "id":"B"}\n')
        self.assertFalse(result['usages'])

    def test_different_origin_not_confirmed(self):
        result=trace('import requests\ndef run():\n return requests.post("https://other.example/v1/invoices",json={"customer_name":"A"})\n')
        self.assertFalse(result['usages'])
        self.assertTrue(result['coverage_gaps'])

    def test_local_wrapper_cross_module(self):
        result=trace('from helper import submit\ndef run():\n return submit({"customer_name":"A"})["id"]\n',
            {'src/helper.py':'import requests\ndef submit(payload):\n return requests.post("https://billing.example.test/v1/invoices",json=payload).json()\n'})
        self.assertIn('response_field',{u['kind'] for u in result['usages']})
        self.assertIn('request_field',{u['kind'] for u in result['usages']})

    def test_httpx_client_and_requests_session(self):
        for setup,call in [('httpx.Client(base_url="https://billing.example.test/v1")','c.post("/invoices",json={"customer_name":"A"})'),('requests.Session()','c.request("POST","https://billing.example.test/v1/invoices",json={"customer_name":"A"})')]:
            result=trace(f'import requests\nimport httpx\ndef run():\n c={setup}\n return {call}\n')
            self.assertTrue(any(u['kind']=='request_field' and u['certainty']=='confirmed' for u in result['usages']))

    def test_dynamic_url_gap(self):
        result=trace('import requests\ndef run(url):\n return requests.post(url,json={"customer_name":"A"})\n')
        self.assertIn('HTTP_TARGET_UNRESOLVED',{g['code'] for g in result['coverage_gaps']})

    def test_path_parameter_matching(self):
        old=copy.deepcopy(OLD);old['paths']['/invoices/{invoice_id}']=old['paths'].pop('/invoices')
        doc=Document(old,'old')
        analyzer=Analyzer({},doc.operations,[])
        self.assertEqual(analyzer.match('POST','https://billing.example.test/v1/invoices/abc'),[('POST /invoices/{invoice_id}','confirmed')])

    def test_local_import_alias(self):
        result=trace('def run():\n from requests import post as send\n return send("https://billing.example.test/v1/invoices",json={"customer_name":"A"})\n')
        self.assertTrue(any(u['kind']=='request_field' for u in result['usages']))

    def test_decorated_callable_reports_gap(self):
        result=trace('@custom_wrapper\ndef run():\n return None\n')
        self.assertIn('DECORATOR_FLOW_UNRESOLVED',{g['code'] for g in result['coverage_gaps']})

    def test_unknown_payload_candidate(self):
        result=trace('import requests\ndef run(payload):\n return requests.post("https://billing.example.test/v1/invoices",json=payload)\n')
        self.assertIn('REQUEST_PAYLOAD_UNRESOLVED',{g['code'] for g in result['coverage_gaps']})
        self.assertFalse(any(u['kind']=='request_field' for u in result['usages']))

    def test_depth_is_bounded(self):
        result=trace('def a():\n return b()\ndef b():\n return c()\ndef c():\n return a()\n',depth=2)
        self.assertIn('CALL_DEPTH_OR_RECURSION',{g['code'] for g in result['coverage_gaps']})

    def test_parse_failure_and_unsupported_library(self):
        self.assertIn('PYTHON_PARSE_FAILED',{g['code'] for g in trace('def broken(')['coverage_gaps']})
        self.assertIn('HTTP_LIBRARY_UNSUPPORTED',{g['code'] for g in trace('import urllib.request')['coverage_gaps']})

    def test_branch_does_not_hide_following_call(self):
        result=trace('import requests\ndef run(x):\n if x:\n  return None\n return requests.post("https://billing.example.test/v1/invoices",json={"customer_name":"A"})\n')
        self.assertTrue(result['usages']);self.assertTrue(result['coverage_gaps'])

    def test_never_executes_source(self):
        with tempfile.TemporaryDirectory() as d:
            sentinel=Path(d)/'should-not-exist'
            trace(f'open({str(sentinel)!r}, "w").write("executed")\nraise RuntimeError("do not run")\n')
            self.assertFalse(sentinel.exists())


class ReportTests(unittest.TestCase):
    def test_report_deterministic_read_only_and_schema_validated(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);repo=root/'repo';shutil.copytree(EXAMPLE,repo)
            before=collect(repo.resolve())[4]
            analyze(repo,root/'one');analyze(repo,root/'two')
            self.assertEqual((root/'one/analysis.json').read_bytes(),(root/'two/analysis.json').read_bytes())
            self.assertEqual(before,collect(repo.resolve())[4])
            report=loads((root/'one/analysis.json').read_text());validate(report,'analysis')
            self.assertFalse(report['execution_performed']);self.assertEqual(len(report['usages']),4)
            with self.assertRaises(ContractError):analyze(repo,root/'one')
            with self.assertRaises(ContractError):analyze(repo,repo/'output')

    def test_source_file_limit_enforced(self):
        with tempfile.TemporaryDirectory() as d:
            repo=Path(d)/'repo';shutil.copytree(EXAMPLE,repo)
            p=repo/'api-migration.json';config=json.loads(p.read_text());config['repository']['max_source_files']=1;p.write_text(json.dumps(config))
            with self.assertRaises(ContractError):collect(repo.resolve())

    def test_traversal_rejected(self):
        from api_migration.analysis import checked_path
        with self.assertRaises(ContractError):checked_path(EXAMPLE.resolve(),'../project.json')

    def test_duplicate_json_rejected(self):
        with self.assertRaises(ContractError):loads('{"x":1,"x":2}')

    def test_mutating_inputs_prevent_publication(self):
        from unittest.mock import patch
        import api_migration.analysis as module
        with tempfile.TemporaryDirectory() as d:
            repo=Path(d)/'repo';shutil.copytree(EXAMPLE,repo)
            actual=module.collect;calls=[]
            def changing(root):
                if calls:
                    (repo/'src/service.py').write_text('def changed():\n return 1\n')
                calls.append(True)
                return actual(root)
            with patch.object(module,'collect',side_effect=changing):
                with self.assertRaises(ContractError):analyze(repo,Path(d)/'output')
            self.assertFalse((Path(d)/'output').exists())

    def test_schema_does_not_allow_verified_claim(self):
        with self.assertRaises(ContractError):validate({'execution_performed':True},'analysis')

    def test_policy_port_matches_29_javascript_vectors(self):
        from api_migration.contracts import assess, config_errors
        vectors=loads(subprocess.check_output(['node',str(ROOT/'tests/export-policy-vectors.cjs')]).decode())
        self.assertEqual(len(vectors),29)
        for row in vectors:
            self.assertEqual(assess(row['b'],row['c'],row['m'])['outcome'],row['expected'])
            self.assertEqual(sorted(assess(row['b'],row['c'],row['m'])['reason_codes']),sorted(row['reference']['reason_codes']))



if __name__=='__main__':unittest.main(verbosity=2)
