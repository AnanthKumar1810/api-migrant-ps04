"""Conservative pre-copy guard; not a general secret detector or redactor."""
from pathlib import PurePosixPath
from .jsonio import ContractError


def check_source(files):
    markers=(b'-----BEGIN PRIVATE KEY-----',b'-----BEGIN RSA PRIVATE KEY-----',
             b'-----BEGIN EC PRIVATE KEY-----',b'-----BEGIN OPENSSH PRIVATE KEY-----')
    for path,data in files.items():
        name=PurePosixPath(path).name.lower()
        if name=='.env' or name.startswith('.env.') or name in {'id_rsa','id_ed25519','id_ecdsa'} or name.endswith('.key') or any(marker in data for marker in markers):
            raise ContractError('Secret-like source file must be removed from the clean migration input before copying: '+path)
