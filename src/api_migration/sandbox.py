"""Fail-closed Linux namespace runner. No repository code executes on the host."""
from __future__ import annotations
import ctypes
import importlib.metadata
import os
import platform
import selectors
import shutil
import signal
import subprocess
import sys
import time
from functools import lru_cache
from dataclasses import dataclass
from pathlib import Path
from .jsonio import canonical, digest, ContractError

ASSETS = Path(__file__).parent / "runner_assets"


@dataclass
class Result:
    returncode: int
    stdout: bytes
    stderr: bytes
    status: str
    duration_ms: int
    pid: int


@lru_cache(maxsize=1)
def _runtime_digest():
    # Byte identity of the actual interpreter, stdlib, installed distributions,
    # sandbox binaries and their direct dynamic libraries. No fabricated image ID.
    import hashlib
    h = hashlib.sha256(b"native-python-runtime-v1\0")
    base = Path(sys.base_prefix)
    # The checking sandbox masks site-packages. Hash only its actual standard
    # library/runtime plus the trusted pip distribution used during preparation.
    for directory, folders, names in os.walk(base):
        folders[:] = sorted(f for f in folders if f not in ("site-packages", "__pycache__"))
        for name in sorted(names):
            file = Path(directory) / name
            if file.is_file() and file.suffix != '.pyc':
                h.update(str(file.relative_to(base)).encode() + b"\0")
                h.update(bytes.fromhex(digest(file.read_bytes())))
    for entry in importlib.metadata.distribution("pip").files:
        if "__pycache__" not in entry.parts and entry.suffix != ".pyc":
            file = Path(importlib.metadata.distribution("pip").locate_file(entry))
            if file.is_file():
                h.update(str(entry).encode() + bytes.fromhex(digest(file.read_bytes())))
    executables = [sys.executable]
    for name in ("bwrap", "unshare"):
        executable = shutil.which(name)
        if not executable:
            raise ContractError(f"Required sandbox tool missing: {name}")
        h.update(bytes.fromhex(digest(Path(executable).read_bytes())))
        executables.append(executable)
    libraries = set()
    for executable in executables:
        linked = subprocess.run(['/usr/bin/ldd', executable], capture_output=True,
                                text=True, timeout=5, env={'PATH':'/usr/bin:/bin'})
        if linked.returncode:
            raise ContractError('Cannot fingerprint trusted runtime libraries')
        for token in linked.stdout.split():
            if token.startswith('/') and Path(token).is_file():
                libraries.add(Path(token).resolve())
    for library in sorted(libraries):
        h.update(str(library).encode() + bytes.fromhex(digest(library.read_bytes())))
    return h.hexdigest()


def environment_identity(config, lock_bytes):
    component_bytes = b''.join(p.read_bytes() for p in sorted(Path(__file__).parent.glob('*.py')))
    dependencies = {name: importlib.metadata.version(name) for name in
                    ('jsonschema', 'attrs', 'jsonschema-specifications', 'referencing', 'rpds-py')}
    return {"profile": "linux-bwrap-offline-v1", "python": platform.python_version(),
            "runtime_digest": _runtime_digest(), "kernel": platform.release(),
            "machine": platform.machine(), "dependency_lock": digest(lock_bytes),
            "controller_digest": digest(component_bytes), "controller_dependencies": dependencies,
            "execution_policy": config["execution"], "preparation_policy": config["preparation"],
            "runner_digest": digest(b"".join(p.read_bytes() for p in sorted(ASSETS.glob("*.py")))),
            "limits": "per-process address-space/CPU; no untrusted fork/exec; fixed harness process graph; no cgroups"}


def command(source: Path, fixture: Path, prepared: Path, output: Path | None,
            mode: str, job: Path, parent_pid: int):
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise ContractError("Only Linux x86-64 native sandbox is qualified")
    bwrap, unshare = shutil.which("bwrap"), shutil.which("unshare")
    if not bwrap or not unshare:
        raise ContractError("Sandbox unavailable; host execution is forbidden")
    args = [bwrap, "--unshare-user", "--unshare-pid", "--unshare-ipc", "--unshare-uts",
            "--die-with-parent", "--new-session", "--cap-drop", "ALL", "--clearenv",
            "--ro-bind", "/usr", "/usr", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    for directory in ("/lib", "/lib64"):
        if Path(directory).exists():
            args += ["--ro-bind", directory, directory]
    args += ["--ro-bind", sys.base_prefix, sys.base_prefix]
    if sys.prefix != sys.base_prefix:
        args += ['--ro-bind', sys.prefix, sys.prefix]
    args += ["--ro-bind", str(source), "/source",
             "--ro-bind", str(fixture), "/fixture", "--ro-bind", str(ASSETS), "/harness",
             "--ro-bind", str(job), "/job.json", "--ro-bind", str(prepared), "/prepared",
             "--setenv", "HOME", "/tmp", "--setenv", "LANG", "C.UTF-8",
             "--setenv", "PYTHONDONTWRITEBYTECODE", "1", "--chdir", "/source"]
    if mode != "prepare":
        for prefix in sorted({sys.prefix, sys.base_prefix}):
            site_packages = Path(prefix) / 'lib/python3.12/site-packages'
            if site_packages.exists():
                args += ['--tmpfs', str(site_packages)]
    if output is not None:
        args += ["--bind", str(output), "/output"]
    scripts = {'prepare':'/harness/prepare.py','check':'/harness/check.py',
               'probe':'/harness/check.py','rename-check':'/harness/check_rename.py'}
    if mode not in scripts:
        raise ContractError('Unregistered sandbox runner mode')
    script = scripts[mode]
    args += [sys.executable, "-I", "-B", "-S" if mode != "prepare" else "-B", script]
    # Network creation is outside bwrap to avoid depending on netlink-route access.
    return [unshare, "--user", "--map-root-user", "--net", sys.executable, "-I", "-B",
            str(ASSETS / "namespace.py"), str(parent_pid), *args]


def execute(argv, timeout=30, log_limit=1024 * 1024, cancel=None, started=None):
    start = time.monotonic()
    child = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             stdin=subprocess.DEVNULL, start_new_session=True,
                             env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}, close_fds=True)
    if started:
        started(child.pid)
    selector = selectors.DefaultSelector()
    selector.register(child.stdout, selectors.EVENT_READ, "stdout")
    selector.register(child.stderr, selectors.EVENT_READ, "stderr")
    data = {"stdout": bytearray(), "stderr": bytearray()}
    status = "completed"
    try:
        while selector.get_map():
            if cancel and cancel():
                status = "cancelled"
                break
            if time.monotonic() - start > timeout:
                status = "timed_out"
                break
            for key, _ in selector.select(0.05):
                chunk = os.read(key.fileobj.fileno(), 65536)
                if not chunk:
                    selector.unregister(key.fileobj)
                    continue
                data[key.data].extend(chunk)
                if sum(map(len, data.values())) > log_limit:
                    status = "output_limit"
                    break
            if status != "completed":
                break
        if status != "completed":
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        try:
            returncode = child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            returncode = child.wait(timeout=2)
        return Result(returncode, bytes(data["stdout"][:log_limit]), bytes(data["stderr"][:log_limit]),
                      status, int((time.monotonic()-start)*1000), child.pid)
    finally:
        selector.close()
        for stream in (child.stdout, child.stderr):
            stream.close()
        if child.poll() is None:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()
