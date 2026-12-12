"""Local review workflow. Run with Python 3.12+, no packages required."""
import argparse
import copy
import hashlib
import json
import mimetypes
import os
import re
import secrets
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import engine
import model


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def pairs_unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON fields are not accepted.')
        result[key] = value
    return result


class Workflow:
    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.token = secrets.token_urlsafe(32)
        self.runs = {}
        self.lock_file = open(self.directory / '.owner', 'a+b')
        self.lock_file.seek(0)
        self.lock_file.write(b'0')
        self.lock_file.flush()
        self.lock_file.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(self.lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(self.lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for path in sorted(self.directory.glob('run-*.json')):
            value = json.loads(path.read_text(encoding='utf-8'))
            if re.fullmatch(r'run-[a-f0-9]{24}', value.get('id', '')):
                self.runs[value['id']] = value

    def save(self, run):
        run['updated_at'] = now()
        temporary = self.directory / (run['id'] + '.tmp')
        temporary.write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(temporary, self.directory / (run['id'] + '.json'))
        self.runs[run['id']] = run

    def event(self, run, action):
        run['events'].append({'at': now(), 'action': action, 'revision': run['revision']})

    def get(self, run_id):
        if run_id not in self.runs:
            raise LookupError('Migration was not found.')
        run = self.runs[run_id]
        if digest(run['input']) != run.get('input_hash'):
            raise RuntimeError('Stored inputs changed. Start a fresh analysis.')
        if run.get('candidate'):
            expected = engine.build_candidate(run['input'], run['candidate']['finding_id'])
            if any(run['candidate'].get(k) != expected[k] for k in ('files', 'diff', 'source_hash', 'candidate_hash')):
                raise RuntimeError('Stored candidate differs from the reviewed supported edit. Start a fresh analysis.')
        if run.get('approved') and (not run.get('candidate') or not run.get('approval') or run['approval'].get('candidate_hash') != run['candidate']['candidate_hash']):
            raise RuntimeError('Stored approval no longer matches the candidate. Review again.')
        if run.get('verification') and (digest(run['verification']) != run.get('verification_hash') or run['verification'].get('candidate_hash') != run['candidate']['candidate_hash']):
            raise RuntimeError('Stored verification changed or no longer matches this candidate. Run verification again.')
        return run

    def analyze(self, inputs):
        if len(self.runs) >= 200:
            raise ValueError('This local workspace has reached 200 migrations. Start with a new state directory.')
        result = engine.analyze(inputs)
        run = {'id': 'run-' + secrets.token_hex(12), 'name': str(inputs.get('name', 'Migration'))[:100],
               'created_at': now(), 'input': copy.deepcopy(inputs), 'input_hash': digest(inputs),
               'analysis': result, 'candidate': None, 'approved': False, 'approval': None,
               'verification': None, 'stage': 'impact', 'revision': 1, 'events': [],
               'verification_supported': all(inputs[k] == engine.sample_input()[k] for k in ('old_spec', 'new_spec', 'files')),
               'verification_reason': 'Only the unchanged registered sample and its constrained candidate may execute. Custom source is analyzed without execution.'}
        self.event(run, 'analysis_completed')
        self.save(run)
        return run

    def act(self, run_id, action, body):
        current = self.get(run_id)
        if type(body.get('revision')) is not int or body['revision'] != current['revision']:
            raise RuntimeError('This view is stale. Reload the migration and review its current revision.')
        run = copy.deepcopy(current)
        if digest(run['input']) != run['input_hash']:
            raise RuntimeError('The stored source changed; start a new analysis before continuing.')
        if action == 'candidate':
            if body.get('mapping_confirmed') is not True:
                raise ValueError('Confirm the mapping before preparing a candidate.')
            finding = next((f for f in run['analysis']['findings'] if f['id'] == body.get('finding_id')), None)
            if not finding or not finding.get('repair_supported'):
                raise ValueError('Select a supported finding with a confirmed mapping.')
            candidate = engine.build_candidate(run['input'], finding['id'])
            if body.get('use_model') is True:
                if body.get('model_consent') is not True:
                    raise ValueError('Confirm sending the selected code and contract finding to the displayed provider before generation.')
                candidate['generation'] = model.propose(run['input'], finding, candidate)
                candidate['mode'] = 'ai_assisted'
                candidate['model_used'] = True
            else:
                candidate['generation'] = {'mode': 'deterministic', 'explanation': 'Applied the confirmed literal request-key mapping; preserved surrounding source.'}
            run.update(candidate=candidate, approved=False, approval=None, verification=None, verification_hash=None, stage='review')
        elif action == 'approve':
            candidate = run['candidate']
            if not candidate:
                raise ValueError('Prepare a candidate before approval.')
            if body.get('reviewed') is not True or body.get('candidate_hash') != candidate['candidate_hash']:
                raise ValueError('Review and approve the exact candidate displayed.')
            run['approved'] = True
            run['approval'] = {'candidate_hash': candidate['candidate_hash'], 'at': now(), 'scope': 'This exact candidate for verification; no repository apply or merge.', 'actor': 'Local operator (not authenticated identity)'}
            run['stage'] = 'approved'
        elif action == 'reject':
            if not run['candidate']:
                raise ValueError('There is no candidate to reject. Return to impact and select a supported mapping.')
            run.update(candidate=None, approved=False, approval=None, verification=None, verification_hash=None, stage='impact')
        elif action == 'verify':
            if not run['candidate'] or not run['approved'] or not run['approval']:
                raise ValueError('Approve the candidate before verification.')
            if run['approval']['candidate_hash'] != run['candidate']['candidate_hash']:
                raise RuntimeError('Candidate changed since approval. Review it again.')
            if body.get('execute_confirmed') is not True:
                raise ValueError('Explicitly confirm running the registered sample checks.')
            if not run['verification_supported']:
                raise ValueError('Execution is unavailable for custom projects. Download an unverified patch and run your own checks in a qualified environment.')
            verification = engine.verify(run['input'], run['candidate'])
            run.update(verification=verification, verification_hash=digest(verification), stage='results')
        else:
            raise LookupError('Action was not found.')
        run['revision'] += 1
        self.event(run, action)
        self.save(run)
        return run

    def export(self, run_id):
        run = copy.deepcopy(self.get(run_id))
        verified = bool(run.get('approved') and run.get('verification') and run['verification'].get('status') == 'passed')
        return {'format': 'migration-studio-review/1', 'exported_at': now(),
                'verification_status': 'passed_declared_sample_checks' if verified else 'not_verified',
                'production_readiness': 'Not established. Only declared checks are covered; review rollout and untested behavior separately.',
                'source_repository_modified': False, 'run': run,
                'integrity_sha256': digest(run), 'integrity_scope': 'Corruption detection only; this is not an authenticated signature.'}


class Handler(BaseHTTPRequestHandler):
    server_version = 'MigrationStudio/1.1'

    def log_message(self, fmt, *args):
        pass

    def reply(self, value, code=200, content_type='application/json', filename=None):
        data = json.dumps(value, ensure_ascii=False).encode() if content_type == 'application/json' else value.encode()
        self.send_response(code)
        self.send_header('Content-Type', content_type + '; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; connect-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
        if filename:
            self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        if self.headers.get_all('Host') != [f'127.0.0.1:{self.server.server_port}']:
            raise ValueError('Use this server through its 127.0.0.1 URL.')
        origins = self.headers.get_all('Origin')
        if origins and origins != [f'http://127.0.0.1:{self.server.server_port}']:
            raise PermissionError('Cross-origin access is not allowed.')

    def do_GET(self):
        try:
            self.allowed()
            route = urlsplit(self.path).path
            workflow = self.server.workflow
            with workflow.lock:
                if route == '/api/status':
                    recent = sorted(workflow.runs.values(), key=lambda r: r['updated_at'], reverse=True)
                    runs = [{'id': r['id'], 'name': r['name'], 'stage': r['stage'], 'updated_at': r['updated_at']} for r in recent]
                    return self.reply({'version': '1.1.0', 'csrf_token': workflow.token, 'model': model.status(), 'execution': {'sample_only': True}, 'runs': runs})
                if route == '/api/sample':
                    return self.reply(engine.sample_input())
                match = re.fullmatch(r'/api/runs/(run-[a-f0-9]{24})(?:/(export|patch))?', route)
                if match:
                    run_id, action = match.groups()
                    run = workflow.get(run_id)
                    if action == 'export':
                        return self.reply(workflow.export(run_id), filename=run_id + '-review.json')
                    if action == 'patch':
                        if not run['candidate']:
                            raise ValueError('No candidate patch exists yet.')
                        return self.reply(run['candidate']['diff'], content_type='text/plain', filename=run_id + '.patch')
                    return self.reply(run)
                files = {'/': 'index.html', '/index.html': 'index.html', '/app.js': 'app.js', '/styles.css': 'styles.css'}
                if route not in files:
                    raise LookupError('Page was not found.')
                filename = files[route]
                return self.reply((ROOT / 'static' / filename).read_text(encoding='utf-8'), content_type=mimetypes.guess_type(filename)[0] or 'text/plain')
        except Exception as error:
            self.handle_error(error)

    def do_POST(self):
        try:
            if self.headers.get_all('Content-Type') != ['application/json'] or self.headers.get('Transfer-Encoding'):
                raise ValueError('Send a single JSON request body.')
            lengths = self.headers.get_all('Content-Length')
            if not lengths or len(lengths) != 1:
                raise ValueError('A single Content-Length is required.')
            length = int(lengths[0])
            if not 0 < length <= 1_000_000:
                raise ValueError('Request is empty or exceeds the 1 MB limit.')
            self.connection.settimeout(10)
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError('Request body did not finish.')
            # Drain a bounded, correctly framed body before rejecting access.
            # Otherwise Windows may reset the connection with unread bytes,
            # hiding the actionable JSON error from the browser.
            self.allowed()
            if self.headers.get_all('X-CSRF-Token') != [self.server.workflow.token]:
                raise PermissionError('Missing or invalid request token. Reload the page.')
            body = json.loads(raw, object_pairs_hook=pairs_unique)
            if not isinstance(body, dict):
                raise ValueError('Request must be a JSON object.')
            route = urlsplit(self.path).path
            with self.server.workflow.lock:
                if route == '/api/analyze':
                    return self.reply(self.server.workflow.analyze(body.get('input')))
                match = re.fullmatch(r'/api/runs/(run-[a-f0-9]{24})/(candidate|approve|verify|reject)', route)
                if not match:
                    raise LookupError('Action was not found.')
                return self.reply(self.server.workflow.act(*match.groups(), body))
        except Exception as error:
            self.handle_error(error)

    def handle_error(self, error):
        if isinstance(error, LookupError):
            code = 404
        elif isinstance(error, PermissionError):
            code = 403
        elif isinstance(error, RuntimeError):
            code = 409
        elif isinstance(error, (ValueError, TypeError, KeyError, SyntaxError, RecursionError)):
            code = 400
        else:
            code = 500
        detail = str(error)[:600] if code != 500 else 'The operation could not complete. Previous committed work is preserved; inspect local setup and retry.'
        self.reply({'error': type(error).__name__, 'detail': detail}, code)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--state-dir', default=str(ROOT / '.state'))
    parser.add_argument('--open', action='store_true', help='Open the local workspace in your default browser')
    args = parser.parse_args()
    workflow = Workflow(args.state_dir)
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.daemon_threads = True
    server.workflow = workflow
    print(f'http://127.0.0.1:{server.server_port}', flush=True)
    if args.open:
        import webbrowser
        threading.Timer(1, lambda: webbrowser.open(f'http://127.0.0.1:{server.server_port}')).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        workflow.lock_file.close()


if __name__ == '__main__':
    main()
