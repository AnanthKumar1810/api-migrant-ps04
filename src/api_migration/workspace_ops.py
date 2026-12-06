"""Stopped-workspace backup/restore; never deletes or overwrites operator data."""
import sqlite3
import tempfile
from pathlib import Path
from .jsonio import ContractError, digest
from .migration_files import inventory, write_tree, require_external_output
from .review_archive import read_archive, write_archive
from .workbench_store import Journal, BUSY


def backup(workspace, output):
    workspace = Path(workspace).resolve(strict=True)
    if not (workspace/'review.sqlite').is_file():
        raise ContractError('No existing workbench journal in workspace')
    output = require_external_output(workspace, output)
    journal = Journal(workspace)  # Fails if a live server owns the workspace.
    try:
        if any(row['stage'] in BUSY for row in journal.list()):
            raise ContractError('Stop active work before backup')
        with tempfile.TemporaryDirectory(prefix='migration-backup-') as temporary:
            database = Path(temporary)/'review.sqlite'
            with journal.connect() as source, sqlite3.connect(database) as target:
                source.backup(target)
                if target.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
                    raise ContractError('Workspace database failed consistency check')
            files = inventory(workspace, max_files=20000, max_bytes=240*1024*1024)
            for name in ('owner.lock', 'review.sqlite-wal', 'review.sqlite-shm'):
                files.pop(name, None)
            files['review.sqlite'] = database.read_bytes()
            result = write_archive(output, files, 'workspace-backup-manifest.json', '0.8')
        result['scope'] = 'Private stopped-workspace backup; source and logs may contain confidential data'
        return result
    finally:
        journal.close()


def restore(archive, output):
    files = read_archive(archive, 'workspace-backup-manifest.json', '0.8')
    if 'review.sqlite' not in files or any(name in files for name in ('owner.lock', 'review.sqlite-wal', 'review.sqlite-shm')):
        raise ContractError('Invalid stopped-workspace backup')
    with tempfile.TemporaryDirectory(prefix='migration-restore-check-') as temporary:
        database = Path(temporary)/'review.sqlite'; database.write_bytes(files['review.sqlite'])
        try:
            with sqlite3.connect(database.as_uri()+'?mode=ro', uri=True) as connection:
                if connection.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
                    raise ContractError('Backup database is corrupt')
                connection.execute('SELECT id,revision,stage,data FROM runs').fetchall()
                connection.execute('SELECT sequence,run_id,type,detail FROM events').fetchall()
        except sqlite3.Error as error:
            raise ContractError('Backup database is not a valid review journal') from error
    output = Path(output).absolute()
    if output.exists():
        raise ContractError('Restore requires a new output directory')
    output.parent.mkdir(parents=True, exist_ok=True)
    write_tree(output, files)
    if inventory(output, max_files=20000, max_bytes=240*1024*1024) != files:
        raise ContractError('Restored workspace differs from backup; do not start it')
    return {'restored': True, 'workspace': str(output), 'files': len(files),
        'archive_sha256': digest(Path(archive).read_bytes()),
        'note': 'Start workbench with the same registered repository. Incomplete actions are recovered as interrupted, never resumed.'}
