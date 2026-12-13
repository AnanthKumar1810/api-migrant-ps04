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
import isolated_verification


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


def analysis_input(value):
    """Decode untouched editor text. Existing object-based API clients still work."""
    if not isinstance(value, dict):
        raise ValueError('Supply an input object.')
    inputs = value.copy()
    for side in ('old_spec', 'new_spec'):
        raw_key = side + '_json'
        if raw_key not in inputs:
            continue
        raw = inputs.pop(raw_key)
        if side in inputs or not isinstance(raw, str):
            raise ValueError(f'{side}: supply either raw JSON text or a contract object.')
        try:
            inputs[side] = json.loads(raw, object_pairs_hook=pairs_unique)
        except json.JSONDecodeError as error:
            raise ValueError(f'{side}: invalid JSON at line {error.lineno}, column {error.colno}.') from None
        except (ValueError, RecursionError) as error:
            raise ValueError(f'{side}: {error}') from None
    return inputs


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
        if run.get('trace_version') == 1:
            run['trace_head'] = run['events'][-1]['event_hash'] if run['events'] else None
            run['review_state_hash'] = digest(self.review_payload(run))
        run['updated_at'] = now()
        temporary = self.directory / (run['id'] + '.tmp')
        temporary.write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(temporary, self.directory / (run['id'] + '.json'))
        self.runs[run['id']] = run

    @staticmethod
    def review_payload(run):
        fields = ('candidate_history', 'review_feedback', 'generation_failures', 'file_states')
        if run.get('state_binding_version') == 2:
            fields += ('semantic_mapping', 'semantic_mapping_history', 'semantic_mapping_preview')
        if 'verification_plan' in run:
            fields += ('verification_plan', 'verification_plan_history')
        return {k: run.get(k) for k in fields}

    def event(self, run, action, details=None):
        event = {'at': now(), 'action': action, 'revision': run['revision']}
        if run.get('trace_version') == 1:
            event.update(sequence=len(run['events']) + 1, state=run['stage'],
                         input_hash=run['input_hash'],
                         candidate_hash=(run.get('candidate') or {}).get('candidate_hash'),
                         previous_hash=run['events'][-1]['event_hash'] if run['events'] else None,
                         details=copy.deepcopy(details or {}))
            event['event_hash'] = digest(event)
        run['events'].append(event)

    @staticmethod
    def check_trace(run):
        if run.get('trace_version') != 1:
            return  # Legacy run records remain readable, without trace claims.
        previous = None
        for number, event in enumerate(run.get('events', []), 1):
            payload = {k: v for k, v in event.items() if k != 'event_hash'}
            if (event.get('sequence') != number or event.get('previous_hash') != previous
                    or event.get('input_hash') != run['input_hash']
                    or event.get('event_hash') != digest(payload)):
                raise RuntimeError('Stored activity trace changed. Keep it unverified and start a fresh analysis.')
            previous = event['event_hash']
        if previous != run.get('trace_head') or run.get('review_state_hash') != digest(Workflow.review_payload(run)):
            raise RuntimeError('Stored review history or activity head changed. Start a fresh analysis.')

    @staticmethod
    def feedback(body):
        comment = body.get('review_comment', '')
        if not isinstance(comment, str) or len(comment) > 2000:
            raise ValueError('Review comments must be text of at most 2000 characters.')
        return comment.strip()

    @staticmethod
    def file_states(run, state):
        originals = {f['path']: f['content'] for f in run['input']['files']}
        changed = {f['path'] for f in (run.get('candidate') or {}).get('files', [])
                   if f['content'] != originals[f['path']]}
        run['file_states'] = [{'path': f['path'], 'state': state if f['path'] in changed else
                              ('DISCOVERED' if not run.get('candidate') else 'UNCHANGED')}
                             for f in run['input']['files']]

    @staticmethod
    def active_attempt(run):
        return next((a for a in reversed(run.get('candidate_history', []))
                     if a['candidate_hash'] == (run.get('candidate') or {}).get('candidate_hash')
                     and a['decision'] != 'rejected'), None)

    def get(self, run_id):
        if run_id not in self.runs:
            raise LookupError('Migration was not found.')
        run = self.runs[run_id]
        if digest(run['input']) != run.get('input_hash'):
            raise RuntimeError('Stored inputs changed. Start a fresh analysis.')
        self.check_trace(run)
        if run.get('candidate'):
            expected = engine.build_candidate(run['input'], run['candidate']['finding_id'], run.get('semantic_mapping') if run['candidate'].get('semantic_mapping') else None)
            if any(run['candidate'].get(k) != expected.get(k) for k in ('files', 'diff', 'source_hash', 'candidate_hash', 'semantic_mapping_hash', 'semantic_mapping')):
                raise RuntimeError('Stored candidate differs from the reviewed supported edit. Start a fresh analysis.')
        if run.get('approved') and (not run.get('candidate') or not run.get('approval') or run['approval'].get('candidate_hash') != run['candidate']['candidate_hash']):
            raise RuntimeError('Stored approval no longer matches the candidate. Review again.')
        if run.get('approved') and run['approval'].get('semantic_mapping_hash') != run['candidate'].get('semantic_mapping_hash'):
            raise RuntimeError('Stored approval no longer matches the semantic mapping. Review again.')
        plan_hash = digest(run['verification_plan']) if run.get('verification_plan') else None
        if run.get('verification_plan_hash') != plan_hash:
            raise RuntimeError('Stored verification plan identity changed.')
        if run.get('approved') and run['approval'].get('verification_plan_hash') != plan_hash:
            raise RuntimeError('Stored approval no longer matches the verification plan. Review again.')
        if run.get('verification') and (digest(run['verification']) != run.get('verification_hash') or run['verification'].get('candidate_hash') != run['candidate']['candidate_hash']):
            raise RuntimeError('Stored verification changed or no longer matches this candidate. Run verification again.')
        if run.get('verification') and run['verification'].get('semantic_mapping_hash') != run['candidate'].get('semantic_mapping_hash'):
            raise RuntimeError('Stored checks no longer match this semantic mapping. Verify again.')
        if run.get('verification', {}) and run['verification'].get('mode') == 'isolated_custom_unittest' and run['verification'].get('verification_plan_hash') != plan_hash:
            raise RuntimeError('Stored custom checks no longer match the test plan.')
        return run

    def analyze(self, inputs):
        if len(self.runs) >= 200:
            raise ValueError('This local workspace has reached 200 migrations. Start with a new state directory.')
        result = engine.analyze(inputs)
        run = {'id': 'run-' + secrets.token_hex(12), 'name': str(inputs.get('name', 'Migration'))[:100],
               'created_at': now(), 'input': copy.deepcopy(inputs), 'input_hash': digest(inputs),
               'analysis': result, 'candidate': None, 'approved': False, 'approval': None,
               'verification': None, 'stage': 'impact', 'revision': 1, 'events': [],
               'verification_supported': engine.verification_profile(inputs) is not None,
               'verification_profile': engine.verification_profile(inputs),
               'verification_reason': 'Custom source requires a reviewed offline unittest plan and qualified Linux isolation. JSON-only mapping checks are also available.',
               'trace_version': 1, 'candidate_history': [], 'review_feedback': [], 'generation_failures': [],
               'state_binding_version': 2, 'semantic_mapping': None, 'semantic_mapping_history': [], 'semantic_mapping_preview': None}
        self.file_states(run, 'DISCOVERED')
        self.event(run, 'analysis_completed', {'summary': result.get('summary'), 'source_hash': result.get('source_hash')})
        self.save(run)
        return run

    def act(self, run_id, action, body):
        current = self.get(run_id)
        if type(body.get('revision')) is not int or body['revision'] != current['revision']:
            raise RuntimeError('This view is stale. Reload the migration and review its current revision.')
        run = copy.deepcopy(current)
        if digest(run['input']) != run['input_hash']:
            raise RuntimeError('The stored source changed; start a new analysis before continuing.')
        if action == 'verification-plan':
            if body.get('tests_reviewed') is not True:
                raise ValueError('Review the maintained tests and offline execution limits before saving.')
            if len(run.get('verification_plan_history', [])) >= 20:
                raise ValueError('This migration reached 20 test plan changes. Start a new analysis.')
            value = json.loads(body['plan_json'], object_pairs_hook=pairs_unique) if isinstance(body.get('plan_json'), str) else body.get('plan')
            prepared = isolated_verification.plan(value, run['input']['files'])
            run.update(verification_plan=prepared, verification_plan_hash=digest(prepared), approved=False, approval=None, verification=None,
                       verification_hash=None, stage='review' if run.get('candidate') else 'impact')
            run.setdefault('verification_plan_history', []).append({'at': now(), 'plan_hash': digest(prepared)})
            attempt = self.active_attempt(run)
            if attempt:
                attempt.update(decision='awaiting_approval', verification=None)
            self.file_states(run, 'AWAITING_APPROVAL')
        elif action == 'map-response':
            if body.get('semantics_confirmed') is not True:
                raise ValueError('Confirm the field meaning and conversion rule before saving the semantic mapping.')
            if len(run.get('semantic_mapping_history', [])) >= 20:
                raise ValueError('This run reached 20 semantic mapping decisions. Start a new analysis.')
            finding = next((f for f in run['analysis']['findings'] if f['id'] == body.get('finding_id')), None)
            prepared = engine.response_mappings.plan(run['input'], finding, body.get('mapping'))
            previous = self.active_attempt(run)
            if previous:
                previous.update(decision='superseded_by_mapping_change', superseded_at=now())
            run.update(state_binding_version=2, semantic_mapping=prepared['mapping'],
                       semantic_mapping_preview={'summary': prepared['summary'], 'edits': prepared['edits'],
                           'old_type': prepared['old_field']['type'], 'new_type': prepared['new_field']['type']},
                       candidate=None, approved=False, approval=None, verification=None, verification_hash=None, stage='impact')
            run.setdefault('semantic_mapping_history', []).append({'at': now(), 'mapping': prepared['mapping']})
            self.file_states(run, 'DISCOVERED')
        elif action == 'candidate':
            if len(run.get('candidate_history', [])) + len(run.get('generation_failures', [])) >= 20:
                raise ValueError('This migration reached 20 proposal actions. Start a new analysis before generating again.')
            if body.get('mapping_confirmed') is not True:
                raise ValueError('Confirm the mapping before preparing a candidate.')
            finding = next((f for f in run['analysis']['findings'] if f['id'] == body.get('finding_id')), None)
            response_mapping = run.get('semantic_mapping') if finding and finding['kind'] == 'response_changed' else None
            if not finding or not (finding.get('repair_supported') or response_mapping and response_mapping['finding_id'] == finding['id']):
                raise ValueError('Select a supported finding with a confirmed mapping.')
            candidate = engine.build_candidate(run['input'], finding['id'], response_mapping)
            if body.get('use_model') is True:
                if body.get('model_consent') is not True:
                    raise ValueError('Confirm sending the selected code and contract finding to the displayed provider before generation.')
                budget = body.get('proposal_attempts', 1)
                if type(budget) is not int or not 1 <= budget <= 3:
                    raise ValueError('Select one, two or three model attempts.')
                try:
                    candidate['generation'] = model.propose(run['input'], finding, candidate,
                        feedback=run.get('review_feedback', []), max_attempts=budget)
                except model.ProposalError as error:
                    failure = {'at': now(), 'finding_id': finding['id'], 'attempts': error.attempts,
                               'reason': str(error), 'previous_candidate_preserved': bool(run.get('candidate'))}
                    run.setdefault('generation_failures', []).append(failure)
                    run['revision'] += 1
                    self.event(run, 'proposal_validation_failed', failure)
                    self.save(run)
                    error.reload_required = True
                    raise
                candidate['mode'] = 'ai_assisted'
                candidate['model_used'] = True
            else:
                candidate['generation'] = {'mode': 'deterministic', 'explanation': candidate['rationale']}
            run.update(candidate=candidate, approved=False, approval=None, verification=None, verification_hash=None, stage='review')
            run.setdefault('candidate_history', []).append({'attempt': len(run.get('candidate_history', [])) + 1,
                'at': now(), 'candidate_hash': candidate['candidate_hash'], 'finding_id': finding['id'],
                'diff': candidate['diff'], 'checks': candidate['checks'], 'generation': candidate['generation'],
                'edits': candidate.get('edits', []), 'blast_radius': candidate.get('blast_radius'),
                'semantic_mapping': candidate.get('semantic_mapping'),
                'decision': 'awaiting_approval', 'verification': None})
            self.file_states(run, 'AWAITING_APPROVAL')
        elif action == 'approve':
            candidate = run['candidate']
            if not candidate:
                raise ValueError('Prepare a candidate before approval.')
            if body.get('reviewed') is not True or body.get('candidate_hash') != candidate['candidate_hash']:
                raise ValueError('Review and approve the exact candidate displayed.')
            if candidate.get('semantic_mapping_hash') != body.get('semantic_mapping_hash'):
                raise ValueError('Review and approve the exact semantic mapping bound to this candidate.')
            plan_hash = digest(run['verification_plan']) if run.get('verification_plan') else None
            if body.get('verification_plan_hash') != plan_hash:
                raise ValueError('Review and approve the saved verification plan with this candidate.')
            run['approved'] = True
            run['approval'] = {'candidate_hash': candidate['candidate_hash'], 'at': now(), 'scope': 'This exact candidate for verification; no repository apply or merge.', 'actor': 'Local operator (not authenticated identity)'}
            run['approval']['semantic_mapping_hash'] = candidate.get('semantic_mapping_hash')
            if plan_hash:
                run['approval']['verification_plan_hash'] = plan_hash
            run['stage'] = 'approved'
            attempt = self.active_attempt(run)
            if attempt:
                attempt.update(decision='approved', approval=copy.deepcopy(run['approval']))
            self.file_states(run, 'APPROVED_FOR_CHECKS')
        elif action == 'reject':
            if not run['candidate']:
                raise ValueError('There is no candidate to reject. Return to impact and select a supported mapping.')
            comment = self.feedback(body)
            if comment:
                if len(run.get('review_feedback', [])) >= 20:
                    raise ValueError('This migration reached 20 review comments. Start a new analysis.')
                run.setdefault('review_feedback', []).append({'at': now(), 'comment': comment,
                    'candidate_hash': run['candidate']['candidate_hash'], 'finding_id': run['candidate']['finding_id']})
            attempt = self.active_attempt(run)
            if attempt:
                attempt.update(decision='rejected', review_comment=comment, rejected_at=now())
            run.update(candidate=None, approved=False, approval=None, verification=None, verification_hash=None, stage='impact')
            self.file_states(run, 'DISCOVERED')
        elif action == 'comment':
            comment = self.feedback(body)
            if not comment or not run['candidate']:
                raise ValueError('Prepare a candidate and write a review comment before saving it.')
            if len(run.get('review_feedback', [])) >= 20:
                raise ValueError('This migration reached 20 review comments. Start a new analysis.')
            run.setdefault('review_feedback', []).append({'at': now(), 'comment': comment,
                'candidate_hash': run['candidate']['candidate_hash'], 'finding_id': run['candidate']['finding_id']})
            # A new review request revokes approval/results until the operator
            # inspects and explicitly approves the candidate again.
            run.update(approved=False, approval=None, verification=None, verification_hash=None, stage='review')
            attempt = self.active_attempt(run)
            if attempt:
                attempt.update(decision='awaiting_approval', review_comment=comment, verification=None)
            self.file_states(run, 'AWAITING_APPROVAL')
        elif action in ('verify', 'verify-examples', 'verify-custom'):
            if not run['candidate'] or not run['approved'] or not run['approval']:
                raise ValueError('Approve the candidate before verification.')
            if run['approval']['candidate_hash'] != run['candidate']['candidate_hash']:
                raise RuntimeError('Candidate changed since approval. Review it again.')
            if run['approval'].get('semantic_mapping_hash') != run['candidate'].get('semantic_mapping_hash'):
                raise RuntimeError('Mapping changed since approval. Review it again.')
            if action == 'verify-custom':
                if body.get('execute_confirmed') is not True or not run.get('verification_plan'):
                    raise ValueError('Save a maintained test plan, approve it with the patch, and explicitly confirm isolated execution.')
                if body.get('verification_plan_hash') != digest(run['verification_plan']):
                    raise ValueError('Execution must match the exact approved test plan.')
                verification = isolated_verification.verify(run['input'], run['candidate'], run['verification_plan'])
            elif action == 'verify-examples':
                if body.get('examples_confirmed') is not True or not run['candidate'].get('semantic_mapping'):
                    raise ValueError('Review the explicit response mapping and confirm its paired expected JSON examples.')
                if 'examples_json' in body:
                    raw_examples = body['examples_json']
                    if 'examples' in body or not isinstance(raw_examples, str) or len(raw_examples.encode('utf-8')) > 64000:
                        raise ValueError('Supply one JSON example document of at most 64 KB.')
                    try:
                        examples = json.loads(raw_examples, object_pairs_hook=pairs_unique)
                    except json.JSONDecodeError as error:
                        raise ValueError('Response examples are not valid JSON: ' + error.msg + f' (line {error.lineno}).') from None
                else:
                    examples = body.get('examples')
                verification = engine.response_mappings.verify_examples(run['input'], run['candidate'], examples)
            elif body.get('execute_confirmed') is not True:
                raise ValueError('Explicitly confirm running the registered sample checks.')
            elif engine.verification_profile(run['input']) is None:
                raise ValueError('For custom projects, save an offline unittest plan and use isolated custom verification. No host execution fallback is allowed.')
            else:
                verification = engine.verify(run['input'], run['candidate'])
            run.update(verification=verification, verification_hash=digest(verification), stage='results')
            attempt = self.active_attempt(run)
            if attempt:
                attempt['verification'] = copy.deepcopy(verification)
            self.file_states(run, ('TESTS_PASSED_SUPPLIED_ISOLATED_CHECKS' if verification.get('mode') == 'isolated_custom_unittest' else 'TESTS_PASSED_DECLARED_FIXTURE') if verification['status'] == 'passed' else
                             'MAPPING_EXAMPLES_PASSED_CODE_UNVERIFIED' if verification['status'] == 'data_passed' else 'CHECKS_FAILED')
        else:
            raise LookupError('Action was not found.')
        run['revision'] += 1
        self.event(run, action, {'file_states': run.get('file_states'),
            'review_comment': run.get('review_feedback', [])[-1:] if action in ('comment', 'reject') else [],
            'attempt': self.active_attempt(run) if action == 'candidate' else None,
            'semantic_mapping': run.get('semantic_mapping') if action == 'map-response' else None,
            'verification': run.get('verification') if action in ('verify', 'verify-examples', 'verify-custom') else None,
            'verification_plan_hash': digest(run['verification_plan']) if run.get('verification_plan') else None})
        self.save(run)
        return run

    def export(self, run_id):
        run = copy.deepcopy(self.get(run_id))
        verified = bool(run.get('approved') and run.get('verification') and run['verification'].get('status') == 'passed' and run['verification'].get('executed'))
        data_passed = bool(run.get('approved') and run.get('verification') and run['verification'].get('status') == 'data_passed')
        candidate = run.get('candidate') or {}
        verification = run.get('verification') or {}
        verified = verified and verification.get('candidate_hash') == candidate.get('candidate_hash')
        summary = {
            'verdict': 'Needs input' if not run.get('approved') else 'Ready to review' if verified else 'Unverified',
            'change': candidate.get('diff'),
            'why': candidate.get('rationale'),
            'checks': verification.get('matrix') or verification.get('comparisons') or [],
            'review': ['Confirm the field meaning and inspect other callers.',
                       'Review outstanding findings and coverage before applying this change.'],
            'other_findings': [f.get('operation') for f in (run.get('analysis') or {}).get('findings', [])
                               if f.get('id') != candidate.get('finding_id')],
        }
        return {'format': 'migration-studio-review/1', 'review_summary': summary, 'exported_at': now(),
                'verification_status': ('passed_supplied_isolated_checks' if run['verification'].get('mode') == 'isolated_custom_unittest' else 'passed_declared_sample_checks') if verified else 'passed_mapping_examples_only' if data_passed else 'not_verified',
                'application_code_verified': verified, 'mapping_examples_passed': data_passed,
                'production_readiness': 'Not established. Only declared checks are covered; review rollout and untested behavior separately.',
                'source_repository_modified': False, 'run': run,
                'integrity_sha256': digest(run), 'integrity_scope': 'Corruption detection only; this is not an authenticated signature.'}


class Handler(BaseHTTPRequestHandler):
    server_version = 'MigrationStudio/1.6'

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
                    return self.reply({'version': '1.6.0', 'csrf_token': workflow.token, 'model': model.status(), 'execution': {'sample_only': False, 'custom_offline_unittest': True, 'qualification_required': True, 'data_only_response_checks': True}, 'runs': runs})
                if route == '/api/shared-helper-example':
                    return self.reply(json.loads((ROOT / 'fixtures' / 'shared-helper-project.json').read_text(encoding='utf-8')))
                if route == '/api/custom-example':
                    return self.reply(json.loads((ROOT / 'fixtures' / 'custom-project.json').read_text(encoding='utf-8')))
                if route == '/api/sample':
                    return self.reply(engine.sample_input())
                if route == '/api/response-sample':
                    return self.reply(engine.response_verification.sample())
                if route == '/api/response-example-cases':
                    return self.reply(engine.response_verification.example_cases())
                if route == '/api/examples':
                    return self.reply({'examples': [
                        {'id': 'local-json-alias', 'name': 'Local payload alias · patch review'},
                        {'id': 'unique-endpoint-method-transport', 'name': 'GET query → POST JSON · patch review'},
                        {'id': 'nested-response-and-unit-change', 'name': 'Nested response / unit change · manual review'},
                        {'id': 'new-required-field-without-value', 'name': 'New required business value · manual review'}]})
                example = re.fullmatch(r'/api/examples/(local-json-alias|unique-endpoint-method-transport|nested-response-and-unit-change|new-required-field-without-value)', route)
                if example:
                    return self.reply(json.loads((ROOT / 'examples' / (example[1] + '.json')).read_text(encoding='utf-8')))
                match = re.fullmatch(r'/api/runs/(run-[a-f0-9]{24})(?:/(export|patch|trace|junit))?', route)
                if match:
                    run_id, action = match.groups()
                    run = workflow.get(run_id)
                    if action == 'export':
                        return self.reply(workflow.export(run_id), filename=run_id + '-review.json')
                    if action == 'trace':
                        return self.reply(''.join(json.dumps(event, ensure_ascii=False) + '\n' for event in run['events']),
                            content_type='application/x-ndjson', filename=run_id + '-activity.jsonl')
                    if action == 'junit':
                        verification = run.get('verification') or {}
                        if verification.get('mode') != 'registered_response_behavior' or not all(row.get('junit_xml') for row in verification.get('matrix', [])):
                            raise ValueError('JUnit is available only after completed registered response behavior checks.')
                        import xml.etree.ElementTree as ET
                        suites = ET.Element('testsuites', name='response-migration-comparisons')
                        for row in verification['matrix']:
                            suite = ET.fromstring(row['junit_xml'])
                            suite.set('name', row['label'])
                            suites.append(suite)
                        return self.reply(ET.tostring(suites, encoding='unicode'), content_type='application/xml', filename=run_id + '-junit.xml')
                    if action == 'patch':
                        if not run['candidate']:
                            raise ValueError('No candidate patch exists yet.')
                        return self.reply(run['candidate']['diff'], content_type='text/plain', filename=run_id + '.patch')
                    return self.reply(run)
                agent_files = {'/agent/' + name: name for name in ('index.html', 'agent.js', 'ui.js', 'samples.js', 'style.css', 'catalog.js')}
                if route in agent_files:
                    asset = agent_files[route]
                    content = (ROOT / 'agent' / asset).read_text(encoding='utf-8')
                    if asset == 'index.html':
                        content = content.replace('<body>', '<body data-studio="yes">', 1)
                    mime = {'html': 'text/html', 'js': 'application/javascript', 'css': 'text/css'}
                    return self.reply(content, content_type=mime[asset.rsplit('.', 1)[1]])
                files = {'/city.js': 'city.js', '/city.css': 'city.css', '/': 'index.html', '/index.html': 'index.html', '/app.js': 'app.js', '/styles.css': 'styles.css'}
                if route not in files:
                    raise LookupError('Page was not found.')
                filename = files[route]
                return self.reply((ROOT / 'static' / filename).read_text(encoding='utf-8'), content_type='text/javascript' if filename.endswith('.js') else mimetypes.guess_type(filename)[0] or 'text/plain')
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
            if route == '/api/intent':
                from intent_planner import plan
                return self.reply(plan(body))
            if route == '/api/explorer/summary':
                from explorer import summarize
                return self.reply(summarize(body))
            if route == '/api/explorer':
                from explorer import graph
                return self.reply(graph(body.get('files'), body.get('tests')))
            with self.server.workflow.lock:
                if route == '/api/analyze':
                    goal = body.get('goal', '')
                    if not isinstance(goal, str) or len(goal)>350:
                        raise ValueError('Use a goal of at most 350 characters.')
                    result = self.server.workflow.analyze(analysis_input(body.get('input')))
                    if goal.strip():
                        from project_goal import choose
                        choice, message = choose(goal, result['analysis']['findings'])
                        result = dict(result, goal_selection={'id':choice,'message':message})
                    return self.reply(result)
                if route == '/api/isolation/doctor':
                    return self.reply(isolated_verification.doctor())
                match = re.fullmatch(r'/api/runs/(run-[a-f0-9]{24})/(candidate|approve|verify|reject|comment|map-response|verify-examples|verification-plan|verify-custom)', route)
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
        self.reply({'error': type(error).__name__, 'detail': detail,
                    'reload_required': bool(getattr(error, 'reload_required', False))}, code)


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
