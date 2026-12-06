"""Single-instance, transactional local review journal; no shared-service auth."""
import json
import os
import sqlite3
import stat
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from .jsonio import ContractError

BUSY = {'analyzing','building','verifying'}


class Conflict(ContractError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


class Journal:
    def __init__(self, root):
        self.root = Path(root).absolute()
        self.root.mkdir(parents=True,exist_ok=True,mode=0o700)
        if self.root.is_symlink() or getattr(self.root.lstat(),'st_file_attributes',0)&1024:
            raise ContractError('Workbench workspace cannot be a link')
        for name in ('owner.lock','review.sqlite','review.sqlite-wal','review.sqlite-shm'):
            file=self.root/name
            if file.exists() or file.is_symlink():
                info=file.lstat()
                if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or getattr(info,'st_file_attributes',0)&1024:
                    raise ContractError('Workspace journal files must be non-linked regular files')
        self.lock = (self.root/'owner.lock').open('a+b')
        self.lock.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                if not self.lock.read(1):
                    self.lock.write(b'0');self.lock.flush()
                self.lock.seek(0)
                msvcrt.locking(self.lock.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as error:
            self.lock.close()
            raise Conflict('Another workbench owns this workspace') from error
        self.path=self.root/'review.sqlite'
        self.closed=False
        try:
            with self.connect() as db:
                db.execute('PRAGMA journal_mode=WAL')
                db.executescript('''
                    CREATE TABLE IF NOT EXISTS runs(
                        id TEXT PRIMARY KEY, revision INTEGER NOT NULL, stage TEXT NOT NULL,
                        cancelled INTEGER NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL,
                        data TEXT NOT NULL, error TEXT);
                    CREATE TABLE IF NOT EXISTS events(
                        sequence INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL,
                        at TEXT NOT NULL, type TEXT NOT NULL, detail TEXT NOT NULL);
                ''')
                for row in db.execute('SELECT id FROM runs WHERE stage IN ("analyzing","building","verifying")').fetchall():
                    db.execute('UPDATE runs SET stage="interrupted",revision=revision+1,updated=?,error=? WHERE id=?',
                        (now(),'Previous workbench stopped before committing this action; start a fresh run.',row['id']))
                    self.event(db,row['id'],'interrupted','Interrupted action was not resumed or declared successful')
        except sqlite3.Error as error:
            self.close()
            raise ContractError("Cannot open review journal; preserve this workspace and choose a fresh workspace") from error

    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path,timeout=5)
        db.row_factory=sqlite3.Row
        try:
            with db:yield db
        finally:db.close()

    def event(self,db,run_id,kind,detail):
        db.execute('INSERT INTO events(run_id,at,type,detail) VALUES(?,?,?,?)',(run_id,now(),kind,detail))

    def _row(self,row):
        if row is None:raise ContractError('Unknown run')
        value=dict(row);value['data']=json.loads(value['data']);value['cancelled']=bool(value['cancelled'])
        return value

    def get(self,run_id):
        with self.connect() as db:
            value=self._row(db.execute('SELECT * FROM runs WHERE id=?',(run_id,)).fetchone())
            value['events']=[dict(row) for row in db.execute('SELECT * FROM events WHERE run_id=? ORDER BY sequence',(run_id,))]
            return value

    def list(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute('SELECT id,revision,stage,created,updated,error FROM runs ORDER BY created DESC LIMIT 100')]

    def create(self):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM runs WHERE stage IN ("analyzing","building","verifying")').fetchone():
                raise Conflict('Another action is active; wait or cancel it')
            run_id='review-'+uuid.uuid4().hex
            stamp=now()
            db.execute('INSERT INTO runs VALUES(?,1,"analyzing",0,?,?,?,NULL)',(run_id,stamp,stamp,'{}'))
            self.event(db,run_id,'analysis_started','Repository snapshot and analysis requested')
            return run_id

    def start(self,run_id,revision,allowed,target,detail):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=self._row(db.execute('SELECT * FROM runs WHERE id=?',(run_id,)).fetchone())
            if type(revision) is not int or row['revision']!=revision:
                raise Conflict('This view is stale; refresh before taking action')
            if row['stage'] not in allowed:
                raise Conflict('Action is unavailable in the current stage')
            if db.execute('SELECT 1 FROM runs WHERE stage IN ("analyzing","building","verifying")').fetchone():
                raise Conflict('Another action is active')
            db.execute('UPDATE runs SET stage=?,revision=revision+1,cancelled=0,updated=?,error=NULL WHERE id=?',(target,now(),run_id))
            self.event(db,run_id,target+'_started',detail)

    def finish(self,run_id,expected_stage,target,patch=None,error=None):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=self._row(db.execute('SELECT * FROM runs WHERE id=?',(run_id,)).fetchone())
            if row['stage']!=expected_stage:raise Conflict('Action no longer owns this run')
            data=row['data']
            if row['cancelled']:
                target='cancelled';error='Cancellation accepted; no new result was committed'
            elif patch:
                data.update(patch)
            db.execute('UPDATE runs SET stage=?,revision=revision+1,updated=?,data=?,error=? WHERE id=?',
                (target,now(),json.dumps(data),error,run_id))
            self.event(db,run_id,target,error or 'Action finished; inspect its evidence and declared limits')

    def cancel(self,run_id,revision):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=self._row(db.execute('SELECT * FROM runs WHERE id=?',(run_id,)).fetchone())
            if type(revision) is not int or row['revision']!=revision:raise Conflict('Stale view')
            if row['stage'] not in BUSY:raise Conflict('No active action to cancel')
            db.execute('UPDATE runs SET cancelled=1,revision=revision+1,updated=? WHERE id=?',(now(),run_id))
            self.event(db,run_id,'cancel_requested','Cancellation requested by local reviewer')

    def log_export(self,run_id):
        with self.connect() as db:self.event(db,run_id,'exported','Committed evidence archive exported')

    def close(self):
        if self.closed:return
        self.closed=True
        if os.name=='nt':
            import msvcrt
            self.lock.seek(0);msvcrt.locking(self.lock.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            fcntl.flock(self.lock,fcntl.LOCK_UN)
        self.lock.close()
