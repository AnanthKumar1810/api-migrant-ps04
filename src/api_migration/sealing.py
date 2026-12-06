"""Detached HMAC receipts for operators who exchange a trusted key separately."""
import hmac
import os
import secrets
import stat
from pathlib import Path
from .jsonio import ContractError, canonical, digest, read_json
from .migration_files import write_json
from .review_archive import validate_review


def create_key(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(secrets.token_bytes(32)); stream.flush(); os.fsync(stream.fileno())
    return {'created': True, 'key_path': str(path.absolute()), 'warning': 'Keep this key outside source, workspaces and exported archives; distribute through a trusted channel.'}


def read_key(path):
    path = Path(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or getattr(info, 'st_file_attributes', 0) & 1024 or info.st_size != 32:
        raise ContractError('Seal key must be a non-linked 32-byte regular file')
    if os.name == 'posix' and stat.S_IMODE(info.st_mode) & 0o077:
        raise ContractError('Seal key must not be accessible to group/other users')
    with path.open('rb') as stream:
        key = stream.read(33)
        after = os.fstat(stream.fileno())
    if len(key) != 32 or (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise ContractError('Seal key changed while reading')
    return key


def seal(path, key_path, output):
    # Seal bytes only after their semantic evidence gate passes.
    result = validate_review(path)
    key = read_key(key_path)
    receipt = {'schema_version': '0.8', 'purpose': 'verified-review-export',
        'algorithm': 'HMAC-SHA256', 'key_id': digest(key)[:24],
        'archive_sha256': result['archive_sha256']}
    receipt['mac'] = hmac.digest(key, canonical(receipt), 'sha256').hex()
    write_json(Path(output), receipt)
    return {'sealed': True, 'key_id': receipt['key_id'], 'archive_sha256': receipt['archive_sha256']}


def verify_seal(path, key_path, receipt_path):
    key = read_key(key_path)
    receipt = read_json(Path(receipt_path), max_bytes=4096)
    if not isinstance(receipt, dict) or set(receipt) != {'schema_version', 'purpose', 'algorithm', 'key_id', 'archive_sha256', 'mac'}:
        raise ContractError('Invalid seal receipt')
    mac = receipt.pop('mac')
    expected = hmac.digest(key, canonical(receipt), 'sha256').hex()
    if not isinstance(mac, str) or not hmac.compare_digest(mac, expected) or receipt.get('key_id') != digest(key)[:24] or receipt.get('purpose') != 'verified-review-export' or receipt.get('schema_version') != '0.8' or receipt.get('algorithm') != 'HMAC-SHA256':
        raise ContractError('Untrusted or altered seal')
    gate = validate_review(path)
    if gate['archive_sha256'] != receipt['archive_sha256']:
        raise ContractError('Seal belongs to different archive bytes')
    return {'seal': 'matched', 'gate': 'passed', 'outcome': gate['outcome'],
        'authenticity': 'Trusted shared-key holder; not a digital signature or authenticated reviewer identity'}
