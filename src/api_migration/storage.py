"""Single-worker local journal with transactional events and restart detection."""
from __future__ import annotations
import fcntl
import json
import os
import signal
import sqlite3
import time
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path
from .jsonio import ContractError, canonical


def process_start(pid):
    try:
        data = Path(f"/proc/{pid}/stat").read_text()
        return data[data.rfind(")") + 2:].split()[19]
    except (OSError, IndexError):
        return None


class Store:
    def __init__(self, root):
        self.root = Path(root).absolute()
        if self.root.is_symlink():
            raise ContractError("Run store cannot be a symlink")
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.db = sqlite3.connect(self.root / "runs.sqlite", timeout=5)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS runs(
          id TEXT PRIMARY KEY, state TEXT NOT NULL, owner_pid INTEGER,
          owner_start TEXT, worker_pid INTEGER, worker_start TEXT,
          cancelled INTEGER NOT NULL DEFAULT 0, heartbeat REAL NOT NULL,
          outcome TEXT, error_code TEXT);
        CREATE TABLE IF NOT EXISTS events(
          run_id TEXT NOT NULL, sequence INTEGER NOT NULL, at TEXT NOT NULL,
          type TEXT NOT NULL, detail TEXT NOT NULL, PRIMARY KEY(run_id,sequence));
        """)
        self.db.commit()

    @contextmanager
    def worker_lease(self):
        with (self.root / "worker.lock").open("a+") as file:
            try:
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise ContractError("Another run holds the local worker lease") from error
            try:
                yield
            finally:
                fcntl.flock(file, fcntl.LOCK_UN)

    def create(self, run_id):
        with self.db:
            self.db.execute("INSERT INTO runs(id,state,owner_pid,owner_start,heartbeat) VALUES(?,?,?,?,?)",
                            (run_id, "running", os.getpid(), process_start(os.getpid()), time.time()))

    def worker(self, run_id, pid):
        with self.db:
            self.db.execute("UPDATE runs SET worker_pid=?,worker_start=?,heartbeat=? WHERE id=?",
                            (pid, process_start(pid), time.time(), run_id))

    def cancelled(self, run_id):
        with self.db:
            self.db.execute("UPDATE runs SET heartbeat=? WHERE id=?", (time.time(), run_id))
        return bool(self.db.execute("SELECT cancelled FROM runs WHERE id=?", (run_id,)).fetchone()[0])

    def cancel(self, run_id):
        with self.db:
            result = self.db.execute("UPDATE runs SET cancelled=1 WHERE id=? AND state='running'", (run_id,))
            if result.rowcount:
                self.event(run_id, 'cancel_requested', 'Cancellation requested by local operator',
                           datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z'))
        return result.rowcount == 1

    def finish(self, run_id, outcome, error_code=None):
        nested = self.db.in_transaction
        self.db.execute("UPDATE runs SET state='completed',outcome=?,error_code=?,worker_pid=NULL,worker_start=NULL,heartbeat=? WHERE id=? AND state='running'",
                        (outcome, error_code, time.time(), run_id))
        if not nested:
            self.db.commit()

    @contextmanager
    def finalization(self, run_id):
        # Serialize accepted cancellation with final artifact/state commitment.
        self.db.execute('BEGIN IMMEDIATE')
        try:
            row = self.db.execute('SELECT state,cancelled FROM runs WHERE id=?',(run_id,)).fetchone()
            if row is None or row['state'] != 'running':
                raise ContractError('Run is not active for finalization')
            yield bool(row['cancelled'])
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def event(self, run_id, kind, detail, at):
        nested = self.db.in_transaction
        try:
            if not nested:
                self.db.execute('BEGIN IMMEDIATE')
            seq = self.db.execute("SELECT COALESCE(MAX(sequence),0)+1 FROM events WHERE run_id=?", (run_id,)).fetchone()[0]
            self.db.execute("INSERT INTO events VALUES(?,?,?,?,?)", (run_id, seq, at, kind, detail))
            if not nested:
                self.db.commit()
        except BaseException:
            if not nested:
                self.db.rollback()
            raise
        return {"sequence": seq, "run_id": run_id, "at": at, "type": kind, "detail": detail}

    def events(self, run_id):
        return [{'sequence': r['sequence'], 'run_id': r['run_id'], 'at': r['at'],
                 'type': r['type'], 'detail': r['detail']}
                for r in self.db.execute('SELECT * FROM events WHERE run_id=? ORDER BY sequence',(run_id,))]

    def status(self, run_id):
        result = self.db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if result is None:
            raise ContractError("Unknown run ID")
        return dict(result)

    def recover(self):
        recovered = []
        with self.worker_lease():
            for row in self.db.execute("SELECT * FROM runs WHERE state='running'").fetchall():
                if process_start(row["owner_pid"]) == row["owner_start"]:
                    continue
                # Never signal a reused PID or a process group not owned by that PID.
                worker = row["worker_pid"]
                if worker and process_start(worker) == row["worker_start"]:
                    try:
                        if os.getpgid(worker) == worker:
                            os.killpg(worker, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                self.finish(row["id"], "VERIFICATION_INCOMPLETE", "OWNER_LOST")
                recovered.append(row["id"])
        return recovered

    def close(self):
        self.db.close()
