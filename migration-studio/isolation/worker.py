"""Trusted Linux broker. Uploaded code executes ONLY under bubblewrap + seccomp."""
import hashlib
import json
import os
from pathlib import Path
import platform
import selectors
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent


def capture(argv, timeout):
    process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
                               env={'PATH': '/usr/bin:/bin', 'MIGRATION_HOST_CANARY': 'must-not-cross'})
    selector = selectors.DefaultSelector()
    for stream in (process.stdout, process.stderr):
        selector.register(stream, selectors.EVENT_READ)
    output = {process.stdout: bytearray(), process.stderr: bytearray()}
    deadline = time.monotonic() + timeout
    reason = None
    try:
        while selector.get_map():
            if time.monotonic() > deadline:
                reason = 'Wall time limit exceeded.'
                break
            for key, _ in selector.select(.1):
                data = os.read(key.fileobj.fileno(), 8192)
                if not data:
                    selector.unregister(key.fileobj)
                else:
                    output[key.fileobj].extend(data)
                if sum(map(len, output.values())) > 128000:
                    reason = 'Worker output limit exceeded.'
                    break
            if reason:
                break
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=5)
        selector.close()
        for stream in output:
            stream.close()
    if reason:
        return {'status': 'failed', 'tests': 0, 'passed': 0, 'failed': 1, 'skipped': 0, 'log': reason}
    try:
        value = json.loads(output[process.stdout])
        if process.returncode or not isinstance(value, dict):
            raise ValueError()
        if 'tests' in value and (any(type(value.get(k)) is not int or not 0 <= value[k] <= 10000 for k in ('tests', 'passed', 'failed', 'skipped'))
                                 or value.get('status') not in ('passed', 'failed') or not isinstance(value.get('log'), str)):
            raise ValueError()
        return value
    except (ValueError, TypeError):
        return {'status': 'failed', 'tests': 0, 'passed': 0, 'failed': 1, 'skipped': 0,
                'log': 'Isolated runner exited or returned invalid output. ' + output[process.stderr].decode(errors='replace')[:3000]}


def execute(source, tests, timeout, mode, comparison='candidate', canary=''):
    with tempfile.TemporaryDirectory(prefix='migration-isolated-') as directory:
        base = Path(directory)
        base.chmod(0o755)
        for folder, files in (('source', source), ('tests', tests)):
            target = base / folder
            target.mkdir(mode=0o755)
            for file in files:
                path = target / file['path']
                # Defense in depth even when invoked without the host adapter.
                relative = Path(file['path'])
                if relative.is_absolute() or '..' in relative.parts or '\\' in file['path'] or ':' in file['path']:
                    raise ValueError('Unsafe input path.')
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(file['content'], encoding='utf-8')
                path.chmod(0o644)
        argv = ['/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--new-session', '--cap-drop', 'ALL',
                '--uid', '65534', '--gid', '65534', '--clearenv', '--ro-bind', '/usr', '/usr']
        for name in ('/lib', '/lib64'):
            if Path(name).exists():
                argv += ['--ro-bind', name, name]
        argv += ['--ro-bind', str(base / 'source'), '/source', '--ro-bind', str(base / 'tests'), '/tests',
                 '--ro-bind', str(ROOT), '/harness', '--ro-bind', str(ROOT.parent / 'vendor'), '/vendor',
                 '--proc', '/proc', '--dev', '/dev', '--size', '33554432', '--tmpfs', '/tmp',
                 '--setenv', 'HOME', '/tmp', '--setenv', 'LANG', 'C.UTF-8',
                 '--chdir', '/source',
                 '--remount-ro', '/', '--remount-ro', '/proc',
                 '/usr/bin/python3', '-I', '-B', '/harness/harness.py', mode, canary]
        return capture(argv, timeout)


def qualify():
    if sys.platform != 'linux' or platform.machine() != 'x86_64':
        raise ValueError('This profile requires Linux x86-64.')
    with tempfile.NamedTemporaryFile(prefix='migration-host-canary-') as canary:
        result = execute([{'path': 'sentinel.py', 'content': '# unchanged\n'}], [], 12, 'probe', canary=canary.name)
    if result.get('status') != 'passed' or not result.get('checks') or not all(result['checks'].values()):
        raise ValueError('Isolation qualification failed: ' + json.dumps(result)[:1800])
    files = [ROOT / name for name in ('worker.py', 'harness.py', 'outcomes.py', 'restrict.py')]
    return {'profile': 'linux-bwrap-offline-unittest/1', 'qualified': True, 'checks': result['checks'],
            'kernel': platform.release(), 'python': platform.python_version(),
            'runner_sha256': hashlib.sha256(b''.join(p.read_bytes() for p in files)).hexdigest(),
            'limits': {'memory_mib': 384, 'cpu_seconds': 5, 'scratch_mib': 32, 'output_bytes': 128000},
            'checked_at_unix': time.time()}


def main():
    try:
        raw = sys.stdin.buffer.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError('Worker request too large.')
        payload = json.loads(raw)
        qualification = qualify()
        report = {'ok': True, 'qualification': qualification}
        if payload['action'] == 'verify':
            prepared = payload['plan']
            if prepared['profile'] != 'linux-bwrap-offline-unittest/1' or type(prepared['timeout_seconds']) is not int or not 2 <= prepared['timeout_seconds'] <= 20:
                raise ValueError('Unknown isolation profile or limits.')
            report['matrix'] = []
            for label, source, comparison in (('Original · supplied checks', payload['source'], 'original'),
                                               ('Candidate · same supplied checks', payload['candidate'], 'candidate')):
                row = execute(source, prepared['files'], prepared['timeout_seconds'], 'tests', comparison)
                row['label'] = label
                report['matrix'].append(row)
        elif payload['action'] != 'doctor':
            raise ValueError('Unknown worker action.')
        print(json.dumps(report))
    except Exception as error:
        print(json.dumps({'ok': False, 'error': str(error)[:2200]}))
        sys.exit(1)


if __name__ == '__main__':
    main()
