"""Strict input parsing, canonical identities, and atomic controller artifacts."""
from __future__ import annotations
import hashlib
import json
import os
import tempfile
from pathlib import Path


class ContractError(ValueError):
    pass


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def loads(text: str):
    def reject(value):
        raise ContractError(f"Non-finite JSON number: {value}")
    try:
        return json.loads(text, object_pairs_hook=_pairs, parse_constant=reject)
    except (ValueError, RecursionError) as error:
        raise ContractError(str(error)) from error


def read_json(path: Path, max_bytes=2 * 1024 * 1024):
    with path.open("rb") as stream:
        data = stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ContractError("JSON input exceeds size limit")
    try:
        return loads(data.decode("utf-8"))
    except UnicodeError as error:
        raise ContractError("JSON must be UTF-8") from error


def canonical(value) -> bytes:
    # Versioned Python profile: finite JSON, ASCII escaping, sorted keys, no whitespace.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix=".write-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(canonical(value) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
