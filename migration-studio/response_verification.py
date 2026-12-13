"""Bounded execution of the exact first-party response sample, never customer code."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent


def sample():
    return json.loads((ROOT / 'fixtures/response-sample.json').read_text(encoding='utf-8'))


def registered(value):
    original = sample()
    return all(value.get(k) == original[k] for k in ('old_spec', 'new_spec', 'files'))


def example_cases():
    records = json.loads((ROOT / 'fixtures/response-cases.json').read_text(encoding='utf-8'))
    return [{'name': c['name'], 'old_response': {'total': c['expected']},
             'new_response': {'billing': {'amount_cents': c['cents']}}, 'expected': c['expected']} for c in records]


def verify(value, candidate):
    import engine as e
    if not registered(value) or not candidate.get('semantic_mapping'):
        return {'status': 'unsupported', 'executed': False, 'matrix': [], 'reason': 'Only the unchanged registered response profile and its independently reconstructed mapping candidate can execute.'}
    expected = e.build_candidate(value, candidate['finding_id'], candidate['semantic_mapping'])
    if any(candidate.get(k) != expected.get(k) for k in ('files', 'diff', 'candidate_hash', 'semantic_mapping_hash')):
        raise e.EngineError('Response candidate differs from the approved, reconstructed semantic edit.')
    if not (ROOT / 'vendor/httpx/__init__.py').is_file():
        raise e.EngineError('Restore the bundled real HTTPX dependency before verification.')
    original = sample()
    matrix = [_run('Original / old API', original['files'], False),
              _run('Original / new API', original['files'], True),
              _run('Candidate / new API', expected['files'], True)]
    declared = json.loads((ROOT / 'fixtures/response-cases.json').read_text(encoding='utf-8'))
    success = e._comparison_passed(matrix, [c['name'] for c in declared], 'missing_total')
    executed = any(bool(row.get('cases')) for row in matrix)
    return {'status': 'passed' if success else 'failed', 'mode': 'registered_response_behavior', 'executed': executed,
        'application_code_executed': executed, 'matrix': matrix, 'candidate_hash': candidate['candidate_hash'],
        'semantic_mapping_hash': expected['semantic_mapping_hash'], 'test_profile': 'registered-invoice-response-v1',
        'reason': 'The explicit mapping preserved all six declared client and downstream service behaviors.' if success else 'Declared behavior checks failed. The candidate remains unverified; revise the mapping and approve again.',
        'environment': {'python': sys.version.split()[0], 'platform': sys.platform, 'httpx': matrix[0].get('httpx_version', 'unavailable'),
                        'runner': 'Exact registered first-party client/service in temporary copies; no arbitrary-code sandbox claim.'},
        'oracle': {'runner_sha256': e.digest((ROOT / 'fixtures/run_response_checks.py').read_text(encoding='utf-8')),
                   'cases_sha256': e.digest((ROOT / 'fixtures/response-cases.json').read_text(encoding='utf-8')),
                   'editable_by_proposal': False},
        'limits': ['Only the exact registered first-party two-file application executes.',
                   'Six controlled cases do not establish general financial, production or customer-repository correctness.',
                   'Custom projects can validate paired JSON examples without executing uploaded code.']}


def _run(label, files, new_api):
    from engine import _incomplete_fixture
    declared = json.loads((ROOT / 'fixtures/response-cases.json').read_text(encoding='utf-8'))
    cases = {c['customer_id']: c for c in declared}
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urlsplit(self.path)
            query = parse_qs(parsed.query)
            customer = query.get('customer_id', [''])[0]
            case = cases.get(customer)
            valid = parsed.path == '/invoice' and set(query) == {'customer_id'} and len(query['customer_id']) == 1 and case is not None
            requests.append({'method': 'GET', 'path': parsed.path, 'query': query, 'status': 200 if valid else 422})
            body = ({'billing': {'amount_cents': case['cents']}} if new_api else {'total': case['expected']}) if valid else {'error': 'Unknown declared test case'}
            data = json.dumps(body).encode('utf-8')
            self.send_response(200 if valid else 422)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def log_message(self, *args):
            pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory(prefix='registered-response-') as temporary:
            folder = Path(temporary)
            # Paths originate in the immutable registered sample/reconstructed candidate,
            # not in untrusted arbitrary request filenames.
            for source in files:
                (folder / source['path']).write_text(source['content'], encoding='utf-8')
            for source, target in [('run_response_checks.py', 'run_checks.py'), ('response-cases.json', 'response-cases.json')]:
                (folder / target).write_bytes((ROOT / 'fixtures' / source).read_bytes())
            completed = subprocess.run([sys.executable, '-B', 'run_checks.py', f'http://127.0.0.1:{server.server_port}', str(ROOT / 'vendor')],
                cwd=folder, capture_output=True, encoding="utf-8", errors="replace", timeout=30,
                env={'SYSTEMROOT': os.environ.get('SYSTEMROOT', ''), 'PYTHONIOENCODING': 'utf-8'})
            try:
                result = json.loads(completed.stdout)
                if (result.get('total') != len(declared) or not isinstance(result.get('cases'), list)
                        or len(result['cases']) != len(declared)):
                    raise ValueError()
            except (ValueError, TypeError, AttributeError):
                result = _incomplete_fixture('Registered check output was invalid or incomplete.')
            result.update(label=label, exit_code=completed.returncode, log=(completed.stdout + completed.stderr)[-16000:], request_log=requests)
            return result
    except subprocess.TimeoutExpired:
        return dict(_incomplete_fixture('Registered response check timed out.', 'timeout'),
                    label=label, exit_code=-1, request_log=requests)
    except OSError as error:
        return dict(_incomplete_fixture(str(error)), label=label, exit_code=-1, request_log=requests)
    finally:
        server.shutdown()
        server.server_close()
