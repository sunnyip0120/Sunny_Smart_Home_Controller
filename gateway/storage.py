"""Store phone credentials and dispatch receipts in SQLite."""

from contextlib import closing, contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
from pathlib import Path
import re
import secrets
import sqlite3
import uuid


DEFAULT_DB = Path("/state/gateway.sqlite3")
TOKEN_PATTERN = re.compile(r"[0-9a-f]{64}")
SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    token_hash BLOB NOT NULL UNIQUE,
    issued_at TEXT NOT NULL,
    revoked_at TEXT
);
CREATE TABLE IF NOT EXISTS receipts (
    device_id TEXT NOT NULL REFERENCES devices(id),
    request_id TEXT NOT NULL,
    action TEXT NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN ('pending', 'ir_sent', 'unknown', 'busy', 'offline')
    ),
    updated_at TEXT NOT NULL,
    PRIMARY KEY (device_id, request_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_pending_dispatch
    ON receipts ((1)) WHERE status = 'pending';
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def digest(token):
    return hashlib.sha256(token.encode("ascii")).digest()


def try_lock(handle):
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


class Storage:
    def __init__(self, path):
        self.path = Path(path)
        self.lock_path = self.path.with_name(self.path.name + ".dispatch.lock")
        with self.connect() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def connect(self, write=False):
        with closing(sqlite3.connect(self.path, timeout=2, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("PRAGMA synchronous = FULL")
            if write:
                db.execute("BEGIN IMMEDIATE")
            with db:
                yield db

    def issue(self, label):
        device_id, token = str(uuid.uuid4()), secrets.token_hex(32)
        with self.connect(write=True) as db:
            db.execute(
                "INSERT INTO devices (id, label, token_hash, issued_at) VALUES (?, ?, ?, ?)",
                (device_id, label, digest(token), now()),
            )
        return device_id, token

    def revoke(self, device_id):
        with self.connect(write=True) as db:
            return db.execute(
                "UPDATE devices SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
                (now(), device_id),
            ).rowcount == 1

    def devices(self):
        with self.connect() as db:
            return db.execute(
                "SELECT id, label, issued_at, revoked_at FROM devices ORDER BY issued_at"
            ).fetchall()

    def authorize(self, token):
        if not TOKEN_PATTERN.fullmatch(token):
            return None
        with self.connect() as db:
            row = db.execute(
                "SELECT id FROM devices WHERE token_hash = ? AND revoked_at IS NULL",
                (digest(token),),
            ).fetchone()
        return row["id"] if row else None

    @staticmethod
    def find(db, device_id, request_id):
        return db.execute(
            "SELECT action, status, updated_at FROM receipts WHERE device_id = ? AND request_id = ?",
            (device_id, request_id),
        ).fetchone()

    @staticmethod
    def recover(db):
        db.execute(
            "UPDATE receipts SET status = 'unknown', updated_at = ? WHERE status = 'pending'",
            (now(),),
        )

    def recover_interrupted(self):
        with self.lock_path.open("a") as lock, self.connect(write=True) as db:
            if try_lock(lock):
                self.recover(db)

    def lookup(self, device_id, request_id):
        with self.connect() as db:
            row = self.find(db, device_id, request_id)
        if row is not None and row["status"] == "pending":
            self.recover_interrupted()
            with self.connect() as db:
                row = self.find(db, device_id, request_id)
        return row

    def submit(self, device_id, request_id, action, dispatch):
        # Keep the file lock through dispatch, but release the SQLite write lock
        # before using the network. A killed worker releases its file lock.
        with self.lock_path.open("a") as lock:
            with self.connect(write=True) as db:
                active = db.execute(
                    "SELECT 1 FROM devices WHERE id = ? AND revoked_at IS NULL", (device_id,)
                ).fetchone()
                if active is None:
                    return None

                existing = self.find(db, device_id, request_id)
                if existing is not None and existing["status"] != "pending":
                    return existing

                owns_slot = try_lock(lock)
                if owns_slot:
                    self.recover(db)
                if existing is not None:
                    return self.find(db, device_id, request_id)

                status = "pending" if owns_slot else "busy"
                db.execute(
                    "INSERT INTO receipts VALUES (?, ?, ?, ?, ?)",
                    (device_id, request_id, action, status, now()),
                )
                if not owns_slot:
                    return self.find(db, device_id, request_id)

            status = dispatch()
            with self.connect(write=True) as db:
                db.execute(
                    """UPDATE receipts SET status = ?, updated_at = ?
                       WHERE device_id = ? AND request_id = ?""",
                    (status, now(), device_id, request_id),
                )
                return self.find(db, device_id, request_id)
