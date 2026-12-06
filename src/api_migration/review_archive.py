"""Bounded archive custody and an offline CI gate; never executes uploaded code."""
import tempfile
import io
import zipfile
from pathlib import Path
from .jsonio import ContractError, canonical, digest, loads
from .snapshot import safe_relative
from .migration_files import write_tree

MAX_ARCHIVE_BYTES = 256 * 1024 * 1024


def read_archive(path, manifest_name='review-export-manifest.json', version='0.6', include_hash=False):
    """Validate before materializing; cap metadata and actual decompressed reads."""
    try:
        with Path(path).open('rb') as source:
            raw_archive=source.read(MAX_ARCHIVE_BYTES+1)
        if len(raw_archive) > MAX_ARCHIVE_BYTES:
            raise ContractError('Compressed archive exceeds size limit')
        with zipfile.ZipFile(io.BytesIO(raw_archive)) as archive:
            entries = archive.infolist()
            names = [e.filename for e in entries]
            if len(names) > 20000 or len(set(n.casefold() for n in names)) != len(names):
                raise ContractError('Duplicate or case-colliding archive paths')
            if sum(e.file_size for e in entries) > MAX_ARCHIVE_BYTES:
                raise ContractError('Uncompressed archive exceeds size limit')
            files = {}
            portable_parts = {}
            total = 0
            for entry in entries:
                if len(entry.filename)>240 or len(entry.filename.split('/'))>32:
                    raise ContractError('Archive path exceeds bounded portable profile')
                safe_relative(entry.filename)
                for index in range(1,len(entry.filename.split('/'))+1):
                    prefix='/'.join(entry.filename.split('/')[:index])
                    folded=prefix.casefold()
                    if folded in portable_parts and portable_parts[folded]!=prefix:
                        raise ContractError('Case-colliding archive directories')
                    portable_parts[folded]=prefix
                mode = entry.external_attr >> 16
                if entry.is_dir() or entry.flag_bits & 1 or mode & 0o170000 not in (0, 0o100000):
                    raise ContractError('Only unencrypted regular archive files are accepted')
                with archive.open(entry) as stream:
                    data = stream.read(min(entry.file_size, MAX_ARCHIVE_BYTES - total) + 1)
                total += len(data)
                if len(data) != entry.file_size or total > MAX_ARCHIVE_BYTES:
                    raise ContractError('Archive data exceeds declared limits')
                files[entry.filename] = data
            # A regular file cannot simultaneously be another entry's directory.
            if any('/'.join(name.split('/')[:i]) in files for name in files for i in range(1, len(name.split('/')))):
                raise ContractError('Archive file/directory collision')
        raw = files.pop(manifest_name, None)
        if raw is None or len(raw) > 8 * 1024 * 1024:
            raise ContractError('Missing or oversized archive manifest')
        expected = {'schema_version': version, 'files': [
            {'path': name, 'sha256': digest(data), 'bytes': len(data)} for name, data in sorted(files.items())]}
        if loads(raw.decode('utf-8')) != expected:
            raise ContractError('Archive contents do not match manifest')
        return (files,digest(raw_archive)) if include_hash else files
    except (zipfile.BadZipFile, zipfile.LargeZipFile, UnicodeError, RuntimeError, NotImplementedError) as error:
        raise ContractError('Malformed or unsupported ZIP archive') from error


def write_archive(path, files, manifest_name, version):
    path = Path(path)
    if manifest_name in files:
        raise ContractError('Reserved archive manifest name')
    if len(files) >= 20000 or sum(map(len, files.values())) > MAX_ARCHIVE_BYTES - 8 * 1024 * 1024:
        raise ContractError('Archive snapshot exceeds bounded profile')
    manifest = {'schema_version': version, 'files': [
        {'path': name, 'sha256': digest(data), 'bytes': len(data)} for name, data in sorted(files.items())]}
    path.parent.mkdir(parents=True, exist_ok=True)
    # Publish through a same-directory temporary file without overwriting output.
    import os
    with tempfile.TemporaryDirectory(prefix='archive-', dir=path.parent) as temporary:
        pending = Path(temporary) / 'archive.zip'
        with zipfile.ZipFile(pending, 'x', zipfile.ZIP_DEFLATED) as archive:
            for name, data in sorted(files.items()):
                safe_relative(name)
                archive.writestr(name, data)
            archive.writestr(manifest_name, canonical(manifest) + b'\n')
        read_archive(pending, manifest_name, version)
        # Same-volume hardlink publication is atomic and refuses an existing name.
        # TemporaryDirectory removes the other link before returning to the caller.
        with pending.open('r+b') as source:os.fsync(source.fileno())
        pending.chmod(0o600)
        os.link(pending,path)
    return {'archive_sha256': digest(path.read_bytes()), 'files': len(files), 'bytes': path.stat().st_size}


def validate_review(path):
    """Reconstruct only bounded data in a temporary directory, never run it."""
    from .candidates import inspect_candidate, require_candidate_approval
    from .contracts import validate
    from .verification import verify_migration_export, assess_verification
    files,archive_hash = read_archive(path,include_hash=True)
    try:
        review = loads(files['review.json'].decode('utf-8'))
        report = loads(files['verification/verification.json'].decode('utf-8'))
        validate(report, 'migration-verification')
        if review['stage'] != 'completed' or review['artifact_errors'] or review['verification'] != report:
            raise ContractError('Review lifecycle or embedded verification disagrees')
        if assess_verification(report) != 'VERIFIED_PATCH' or report['outcome'] != 'VERIFIED_PATCH' or report['verified'] is not True or review['display_outcome'] != 'VERIFIED_PATCH':
            raise ContractError('CI gate requires complete VERIFIED_PATCH evidence')
        with tempfile.TemporaryDirectory(prefix='migration-review-check-') as directory:
            base = Path(directory)
            for field in ('bundle', 'verification'):
                selected = {name[len(field)+1:]: data for name, data in files.items() if name.startswith(field + '/')}
                write_tree(base/field, selected)
            context = inspect_candidate(base/'bundle')
            approval = require_candidate_approval(base/'bundle', context)
            verify_migration_export(base/'verification')
            if report['context'] != context or report['approval'] != approval:
                raise ContractError('Verification is not bound to the reviewed candidate')
            candidate=review['candidate']
            if candidate['context']!=context or candidate['context_hash']!=digest(canonical(context)) or candidate['approved'] is not True or candidate['diff'].encode('utf-8')!=files['bundle/candidate.patch']:
                raise ContractError('Displayed candidate differs from reviewed artifact')
            for check in report['checks']:
                safe_relative(check['log_path'])
                if digest(files['verification/'+check['log_path']]) != check['log_sha256']:
                    raise ContractError('Verification log digest mismatch')
        return {'gate': 'passed', 'outcome': 'VERIFIED_PATCH', 'context': context,
                'archive_sha256': archive_hash,
                'scope': report['scope'], 'authenticity': 'Requires a separately trusted seal; manifest alone is not authentication'}
    except (KeyError, TypeError, UnicodeError) as error:
        raise ContractError('Incomplete review export') from error
