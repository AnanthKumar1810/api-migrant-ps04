"""Offline custom unittest adapter. Never imports uploaded Python on the host."""
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
PROFILE = 'linux-bwrap-offline-unittest/1'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def plan(value, source_files):
    if not isinstance(value, dict) or set(value) != {'files', 'timeout_seconds'}:
        raise ValueError('Supply test files and timeout_seconds; custom commands and dependency installation are unavailable.')
    timeout = value['timeout_seconds']
    if type(timeout) is not int or not 2 <= timeout <= 20:
        raise ValueError('Choose a wall timeout of 2–20 seconds per comparison.')
    files = value['files']
    if not isinstance(files, list) or not 1 <= len(files) <= 20:
        raise ValueError('Supply 1–20 maintained unittest Python files.')
    names = {f['path'].casefold() for f in source_files}
    clean = []
    for file in files:
        if not isinstance(file, dict) or set(file) != {'path', 'content'}:
            raise ValueError('Each test needs exactly a relative path and content.')
        path, content = file['path'], file['content']
        if not isinstance(path, str) or not re.fullmatch(r'test_[A-Za-z0-9_]{1,80}\.py', path) or path.casefold() in names:
            raise ValueError('Use distinct top-level test_*.py names, separate from application source files.')
        if not isinstance(content, str) or not content.strip():
            raise ValueError('Test source must be nonempty text.')
        names.add(path.casefold())
        ast.parse(content, filename=path)  # Parse only; never import here.
        clean.append({'path': path, 'content': content})
    if sum(len(f['content'].encode()) for f in clean) > 128000:
        raise ValueError('Tests must total at most 128 KB.')
    return {'profile': PROFILE, 'framework': 'unittest', 'files': sorted(clean, key=lambda f: f['path']),
            'timeout_seconds': timeout, 'network': 'No sockets; use unittest.mock / HTTPX MockTransport.',
            'dependencies': 'Python standard library and bundled HTTPX only; no installation.',
            'scope': 'Original and candidate against the same maintained tests. Test expectations define coverage.'}


def command():
    worker = ROOT / 'isolation' / 'worker.py'
    if os.name == 'nt':
        wsl = shutil.which('wsl.exe') or str(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'wsl.exe')
        drive, rest = os.path.splitdrive(str(worker))
        if not drive or not Path(wsl).is_file():
            raise ValueError('Linux isolation is unavailable. Install WSL2 Ubuntu with Python 3 and bubblewrap; no host execution fallback is used.')
        linux_path = '/mnt/' + drive[0].lower() + rest.replace('\\', '/')
        return [wsl, '-d', 'Ubuntu', '--exec', '/usr/bin/python3', '-I', '-B', linux_path]
    if sys.platform != 'linux':
        raise ValueError('Custom checks require qualified Linux x86-64 isolation.')
    return ['/usr/bin/python3', '-I', '-B', str(worker)]


def invoke(payload, timeout):
    # Fixed program + structured stdin. No shell, operator command or env forwarding.
    env = {k: os.environ[k] for k in ('SystemRoot', 'WINDIR', 'PATH', 'TEMP', 'TMP') if k in os.environ}
    try:
        result = subprocess.run(command(), input=json.dumps(payload), capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError('Linux isolation did not complete. Check WSL Ubuntu / bubblewrap setup. Custom code was not run on the host.') from error
    try:
        report = json.loads(result.stdout)
    except (ValueError, UnicodeError):
        raise ValueError('Linux isolation is unavailable or returned an invalid report. No host fallback is allowed.') from None
    if result.returncode or not report.get('ok'):
        raise ValueError('Isolated checks blocked: ' + str(report.get('error', 'worker failed'))[:400])
    return report


def doctor():
    return invoke({'action': 'doctor'}, 35)['qualification']


def _demonstrated(original, candidate_row, candidate, required):
    """A passing candidate alone cannot establish a repaired regression."""
    if (original.get('status') != 'failed' or original.get('tests') != candidate_row['tests']
            or not original.get('test_ids_sha256')
            or original['test_ids_sha256'] != candidate_row.get('test_ids_sha256')):
        return False
    counts = ('passed', 'failed', 'skipped', 'assertion_failures', 'execution_errors',
              'discovery_errors', 'expected_failures', 'unexpected_successes')
    if any(type(original.get(k)) is not int or original[k] < 0 for k in counts):
        return False
    if any(original[k] for k in ('skipped', 'discovery_errors', 'expected_failures', 'unexpected_successes')):
        return False
    if (not original['failed'] or original['passed'] + original['failed'] != original['tests']
            or original['failed'] != original['assertion_failures'] + original['execution_errors']):
        return False

    # Each failing assertion must come from a test that reached an affected
    # call. A passing test reaching that line cannot substitute for it.
    if original['assertion_failures']:
        groups = original.get('assertion_sites')
        if not groups or not all(any([p, line] in group for p, line in required) for group in groups):
            return False

    # A missing legacy response key is expected only at a mapped read.
    # Other exceptions, even failures inside application code, are inconclusive.
    if original['execution_errors']:
        reads = original.get('failed_reads', [])
        mapping = candidate.get('semantic_mapping')
        if not mapping or len(reads) != original['execution_errors']:
            return False
        keys = {part.replace('~1', '/').replace('~0', '~') for part in mapping['old_path'].split('/')[1:]}
        allowed = {(e['path'], e['line'], key) for e in candidate['edits']
                   if e['kind'] == 'explicit_response_mapping' for key in keys}
        if not all(tuple(read) in allowed for read in reads):
            return False
    return True


def verify(inputs, candidate, prepared):
    checked = plan({'files': prepared['files'], 'timeout_seconds': prepared['timeout_seconds']}, inputs['files'])
    if checked != prepared:
        raise ValueError('The saved verification plan changed. Save and review it again.')
    # Every execution requalifies the actual worker; the UI status is not authority.
    report = invoke({'action': 'verify', 'source': inputs['files'], 'candidate': candidate['files'],
                     'plan': prepared}, 45 + prepared['timeout_seconds'] * 2)
    rows = report['matrix']
    originals = {f['path']: f['content'] for f in inputs['files']}
    changed = {f['path'] for f in candidate['files'] if originals.get(f['path']) != f['content']}
    observed = set(rows[1].get('executed_source_files', []))
    source_observed = bool(changed) and changed <= observed
    lines = rows[1].get('executed_lines', {})
    required = {(e['path'], e.get('call_line') or e['line']) for e in candidate['edits']}
    missing = sorted((p, line) for p, line in required if line not in lines.get(p, []))
    passed = (bool(required) and not missing and rows[1]['status'] == 'passed' and rows[1]['tests'] > 0 and not rows[1]['skipped']
              and rows[1]['failed'] == 0 and rows[1]['passed'] == rows[1]['tests'] and source_observed)
    return {'status': 'passed' if passed else 'failed', 'mode': 'isolated_custom_unittest',
            'executed': True, 'application_code_executed': bool(observed),
            'candidate_hash': candidate['candidate_hash'], 'semantic_mapping_hash': candidate.get('semantic_mapping_hash'),
            'verification_plan_hash': digest(prepared), 'qualification': report['qualification'],
            'matrix': rows, 'regression_demonstrated': passed and _demonstrated(rows[0], rows[1], candidate, required),
            'source_observation': {'changed_files': sorted(changed), 'executed_files': sorted(observed),
                                   'all_changed_files_observed': source_observed,
                                   'missing_call_lines': missing,
                                   'scope': 'Call-line execution observation only; not branch coverage or a tamper-proof oracle.'},
            'reason': 'Candidate checks passed and each declared call line was observed.' if passed else
                      'Candidate checks failed, were incomplete, or did not reach every declared call line. Inspect counts, logs and source observation.',
            'scope': 'These results cover supplied offline unittest checks in qualified Linux isolation. Coverage and assertions are supplied by the operator; this is not proof of production correctness.',
            'limitations': ['No sockets, subprocesses or threads.', 'No packages beyond standard library and bundled HTTPX.',
                           'Per-process resource limits; no cgroup aggregate accounting.',
                           'Tests and application share a Python process; results are not a tamper-proof oracle against malicious test evasion.']}
