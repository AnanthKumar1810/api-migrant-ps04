"""Fixed first-party behavior oracle. Never editable through migration input."""
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(sys.argv[2]).resolve()))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import httpx
import client
client.API_BASE_URL = sys.argv[1]
import service

declared = json.loads(Path('response-cases.json').read_text(encoding='utf-8'))
records = []
suite = ET.Element('testsuite', name='registered-response-semantics', tests=str(len(declared)))
for case in declared:
    test = ET.SubElement(suite, 'testcase', name=case['name'], classname='service.invoice_summary')
    try:
        result = service.invoice_summary(case['customer_id'])
        assert set(result) == {'amount', 'display'}, 'Service result shape changed'
        assert type(result['amount']) is float, 'Legacy numeric return type must remain float'
        assert result['amount'] == case['expected'], 'Amount or unit conversion differs from the declared legacy value'
        assert result['display'] == case['display'], 'Downstream display behavior changed'
        records.append({'name': case['name'], 'status': 'passed'})
    except Exception as error:
        detail = str(error)[:350]
        ET.SubElement(test, 'failure', message=detail)
        missing_total = isinstance(error, KeyError) and error.args == ('total',)
        records.append({'name': case['name'], 'status': 'failed', 'reason': detail,
                        'failure_kind': 'missing_total' if missing_total else 'unexpected_error'})
passed = sum(c['status'] == 'passed' for c in records)
suite.set('failures', str(len(records) - passed))
print(json.dumps({'passed': passed, 'failed': len(records) - passed, 'total': len(records), 'cases': records,
                  'httpx_version': httpx.__version__, 'junit_xml': ET.tostring(suite, encoding='unicode')}, ensure_ascii=False))
sys.exit(0 if passed == len(records) else 1)
