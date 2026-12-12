"""Irreversible Linux x86-64 syscall and per-process limits for evaluated Python."""
import ctypes
import errno
import os
import platform
import resource


def restrict(memory_mib=512, cpu_seconds=10):
    if platform.machine() != "x86_64":
        raise RuntimeError("This sandbox profile is qualified only on Linux x86-64")
    resource.setrlimit(resource.RLIMIT_AS, (memory_mib * 1024 * 1024,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 1))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NOFILE, (128, 128))
    resource.setrlimit(resource.RLIMIT_FSIZE, (8 * 1024 * 1024,) * 2)
    # The trusted harness has a fixed process graph. Evaluated code cannot fork,
    # exec, ptrace, signal peers, remount, enter namespaces or create io_uring.
    forbidden = [41, 53, 56, 57, 58, 59, 62, 101, 135, 155, 165, 166, 169,
                 172, 173, 200, 234, 246, 248, 249, 250, 272, 298, 304,
                 308, 310, 311, 321, 322, 425, 426, 427, 435, 438]
    class Filter(ctypes.Structure):
        _fields_ = [("code", ctypes.c_ushort), ("jt", ctypes.c_ubyte),
                    ("jf", ctypes.c_ubyte), ("k", ctypes.c_uint)]
    class Program(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ushort), ("filter", ctypes.POINTER(Filter))]
    # Reject other ABIs, including x32 (its syscall numbers have bit 30 set).
    instructions = [(0x20, 0, 0, 4), (0x15, 1, 0, 0xC000003E),
                    (0x06, 0, 0, 0x80000000), (0x20, 0, 0, 0),
                    (0x35, 0, 1, 0x40000000), (0x06, 0, 0, 0x80000000)]
    for syscall in forbidden:
        instructions.extend([(0x15, 0, 1, syscall), (0x06, 0, 0, 0x00050000 | errno.EPERM)])
    instructions.append((0x06, 0, 0, 0x7FFF0000))
    filters = (Filter * len(instructions))(*(Filter(*i) for i in instructions))
    program = Program(len(instructions), filters)
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(38, 1, 0, 0, 0) or libc.prctl(22, 2, ctypes.byref(program), 0, 0):
        raise OSError(ctypes.get_errno(), "seccomp unavailable")

