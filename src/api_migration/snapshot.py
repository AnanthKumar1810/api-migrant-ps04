"""Descriptor-relative, no-follow repository snapshots with byte-exact identities."""
from __future__ import annotations
import hashlib
import os
import stat
import struct
import re
from pathlib import Path, PurePosixPath
from .jsonio import ContractError, digest

EXCLUDED = {".git", ".runs", ".venv", "node_modules", "__pycache__", ".pytest_cache",
            ".gitignore", ".gitattributes", ".editorconfig", ".github"}


def safe_relative(value: str):
    p = PurePosixPath(value)
    if not value or p.is_absolute() or "\\" in value or ":" in value or any(v in ("", ".", "..") for v in value.split("/")):
        raise ContractError("Unsafe relative path")
    if value.startswith('.') or any(not re.fullmatch(r'[A-Za-z0-9_.-]+', part) for part in p.parts):
        raise ContractError('Path outside the Phase 1 ASCII relative-path profile')
    devices={'CON','PRN','AUX','NUL'}|{'COM'+str(i) for i in range(1,10)}|{'LPT'+str(i) for i in range(1,10)}
    if any(part.endswith('.') or part.split('.')[0].upper() in devices for part in p.parts):
        raise ContractError('Non-portable reserved path component')
    return p.parts


def read_beneath(root: Path, relative: str, limit=16 * 1024 * 1024):
    parts = safe_relative(relative)
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            os.close(directory)
            directory = child
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        try:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > limit:
                raise ContractError("Only bounded, non-hardlinked regular files are accepted")
            chunks = []
            remaining = limit + 1
            while remaining:
                chunk = os.read(fd, min(65536, remaining))
                if not chunk:
                    break
                chunks.append(chunk)
                remaining -= len(chunk)
            data = b"".join(chunks)
            after = os.fstat(fd)
            identity = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
            if identity(before) != identity(after) or len(data) != before.st_size or len(data) > limit:
                raise ContractError("Input changed while reading")
            return data
        finally:
            os.close(fd)
    finally:
        os.close(directory)


def inventory(root: Path, max_files=5000, max_bytes=64 * 1024 * 1024, exclude=True):
    if root.is_symlink():
        raise ContractError("Repository root cannot be a symlink")
    root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    result = []
    total = 0
    def visit(fd, prefix):
        nonlocal total
        before = os.fstat(fd)
        for name in sorted(os.listdir(fd)):
            if exclude and (name in EXCLUDED or name == ".env" or name.startswith(".env.") or name.endswith((".pem", ".key"))):
                continue
            rel = prefix + name
            safe_relative(rel)
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if stat.S_ISLNK(info.st_mode):
                raise ContractError("Symlink in repository snapshot")
            if stat.S_ISDIR(info.st_mode):
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                try:
                    opened = os.fstat(child)
                    if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
                        raise ContractError("Directory changed during snapshot")
                    visit(child, rel + "/")
                finally:
                    os.close(child)
            elif stat.S_ISREG(info.st_mode):
                data = read_beneath(root, rel, min(16 * 1024 * 1024, max_bytes))
                total += len(data)
                if len(result) >= max_files or total > max_bytes:
                    raise ContractError("Repository snapshot exceeds configured limits")
                result.append((rel, data))
            else:
                raise ContractError("Special file in repository snapshot")
        after = os.fstat(fd)
        if (before.st_mtime_ns, before.st_ctime_ns) != (after.st_mtime_ns, after.st_ctime_ns):
            raise ContractError("Directory changed during snapshot")
    try:
        visit(root_fd, "")
    finally:
        os.close(root_fd)
    return sorted(result)


def tree_digest(files):
    h = hashlib.sha256(b"api-migration-tree-v1\0")
    for name, data in sorted(files):
        encoded = name.encode("utf-8")
        h.update(struct.pack(">Q", len(encoded)))
        h.update(encoded)
        h.update(struct.pack(">Q", len(data)))
        h.update(data)
    return h.hexdigest()


def snapshot(root: Path, target: Path, config):
    root, target = root.absolute(), target.absolute()
    if target.resolve().is_relative_to(root.resolve()):
        raise ContractError("Snapshot destination must be outside the repository")
    files = inventory(root)
    source = [(p, d) for p, d in files if any(p == r or p.startswith(r + "/") for r in config["repository"]["source_roots"])]
    if not source or len(source) > config["repository"]["max_source_files"] or sum(len(d) for _, d in source) > config["repository"]["max_source_bytes"]:
        raise ContractError("Source scope is empty or exceeds configured limits")
    target.mkdir(mode=0o700)
    for name, data in files:
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.write_bytes(data)
        path.chmod(0o444)
    # Re-read the live repository to reject a mixed revision during copying.
    if tree_digest(inventory(root)) != tree_digest(files):
        raise ContractError("Repository changed during snapshot")
    for directory in sorted((p for p in target.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        directory.chmod(0o555)
    target.chmod(0o555)
    return {"source_hash": tree_digest(source), "repository_hash": tree_digest(files),
            "files": [{"path": p, "sha256": digest(d), "bytes": len(d)} for p, d in files]}
