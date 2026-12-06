"""Trusted bootstrap: create loopback inside an already isolated network namespace."""
import ctypes
import fcntl
import os
import socket
import struct
import sys

parent = int(sys.argv[1])
libc = ctypes.CDLL(None, use_errno=True)
if libc.prctl(1, 9, 0, 0, 0) != 0 or os.getppid() != parent:
    raise SystemExit("Parent-death protection unavailable")
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as control:
    flags = fcntl.ioctl(control, 0x8913, struct.pack("16sh", b"lo", 0))
    value = struct.unpack("16sh", flags[:18])[1]
    fcntl.ioctl(control, 0x8914, struct.pack("16sh", b"lo", value | 1))
os.execv(sys.argv[2], sys.argv[2:])
