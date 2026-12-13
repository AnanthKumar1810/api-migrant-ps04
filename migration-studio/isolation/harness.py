"""Trusted entrypoint: install irreversible limits BEFORE any custom import."""
import contextlib
import io
import json
import os
from pathlib import Path
import resource
import sys
import unittest

sys.path.insert(0, '/harness')
from outcomes import EvidenceResult
from restrict import restrict
restrict(memory_mib=384, cpu_seconds=5)

# Enforce this for the probe and both comparisons before loading any user code.
private_network = os.readlink('/proc/self/ns/net') != sys.argv[3]
if not private_network:
    raise RuntimeError('A private network namespace is required.')


def probe():
    import socket
    import subprocess
    checks = {}
    def blocked(name, action):
        try:
            action()
            checks[name] = False
        except OSError:
            checks[name] = True
    checks['non_root'] = os.getuid() == 65534 and os.getgid() == 65534
    checks['pid_namespace'] = os.getpid() <= 3
    checks['private_network_namespace'] = private_network
    checks['clean_environment'] = set(os.environ) <= {'HOME', 'LANG', 'PWD', 'MIGRATION_COMPARISON'}
    checks['windows_mount_hidden'] = not Path('/mnt').exists()
    checks['host_home_hidden'] = not Path('/home').exists() and not Path('/root').exists()
    checks['host_canary_hidden'] = not Path(sys.argv[2]).exists()
    checks['readonly_source'] = Path('/source/sentinel.py').read_text() == '# unchanged\n'
    blocked('source_write_blocked', lambda: Path('/source/sentinel.py').write_text('changed'))
    blocked('tests_write_blocked', lambda: Path('/tests/new.py').write_text('changed'))
    blocked('root_write_blocked', lambda: Path('/escape').write_text('changed'))
    blocked('proc_write_blocked', lambda: Path('/proc/sys/kernel/hostname').write_text('changed'))
    blocked('fork_blocked', os.fork)
    blocked('exec_blocked', lambda: subprocess.run(['/usr/bin/true'], check=True))
    for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX, 40):
        blocked('socket_family_' + str(family) + '_blocked', lambda family=family: socket.socket(family))
    Path('/tmp/check').write_text('scratch')
    checks['scratch_available'] = Path('/tmp/check').read_text() == 'scratch'
    checks['memory_limit'] = resource.getrlimit(resource.RLIMIT_AS)[0] == 384 * 1024 * 1024
    checks['cpu_limit'] = resource.getrlimit(resource.RLIMIT_CPU)[0] == 5
    proc = Path('/proc/self/status').read_text()
    checks['seccomp_active'] = 'Seccomp:\t2' in proc and 'NoNewPrivs:\t1' in proc
    checks['capabilities_dropped'] = 'CapEff:\t0000000000000000' in proc
    return {'status': 'passed' if all(checks.values()) else 'failed', 'checks': checks}


class Output(io.StringIO):
    def write(self, text):
        if self.tell() + len(text) > 32000:
            raise RuntimeError('Test output limit exceeded (32 KB).')
        return super().write(text)


def tests():
    sys.path[:0] = ['/tests', '/source', '/vendor']
    log = Output()
    observed = set()
    lines = {}
    result = None

    def make_result(*args, **kwargs):
        nonlocal result
        result = EvidenceResult(*args, **kwargs)
        return result

    def trace_source(frame, event, arg):
        filename = frame.f_code.co_filename
        # Trace application lines only. The global call hook still sees calls
        # into /source from tests and dependencies, including nested callbacks.
        if not filename.startswith('/source/'):
            return None
        if event == 'line':
            path = filename[len('/source/'):]
            observed.add(path)
            if result is not None:
                result.observe(path, frame.f_lineno)
            lines.setdefault(path, set()).add(frame.f_lineno)
        return trace_source
    try:
        sys.settrace(trace_source)
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            suite = unittest.defaultTestLoader.discover('/tests', pattern='test_*.py')
            runner = unittest.TextTestRunner(stream=log, verbosity=2, resultclass=make_result)
            runner.run(suite)
        return dict(result.summary(), log=log.getvalue(), executed_source_files=sorted(observed),
                    executed_lines={path: sorted(nums) for path, nums in lines.items()})
    except BaseException as error:
        return {'status': 'failed', 'tests': 0, 'passed': 0, 'failed': 1, 'skipped': 0,
                'log': log.getvalue()[:32000] + '\nRunner stopped: ' + str(error)[:500], 'executed_source_files': sorted(observed)}
    finally:
        sys.settrace(None)


print(json.dumps(probe() if sys.argv[1] == 'probe' else tests()), flush=True)
