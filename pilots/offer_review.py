"""Offline rehearsal only. No dispatch API, recipient, credentials or live database.

The caller supplies a dedicated disposable SQLite connection per worker. Only
opaque case keys and fingerprints are stored. A test decision is never a grant.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import re
import sqlite3
from secrets import token_hex


@dataclass(frozen=True)
class Draft:
    text: str
    pin: str
    attachment: str


def _valid(value):
    return type(value) is str and re.fullmatch("[a-f0-9]{64}", value)


def _digest(case, draft):
    if (not _valid(case) or type(draft) is not Draft or not _valid(draft.pin)
            or not _valid(draft.attachment) or type(draft.text) is not str
            or not draft.text.strip() or len(draft.text) > 2048):
        raise ValueError("Expected a local draft")
    raw = json.dumps([case, draft.pin, draft.attachment, draft.text], ensure_ascii=False).encode("utf-8")
    return sha256(raw).hexdigest()


class ReviewQueue:
    """Compare-and-swap by random edition, even when older text is restored."""

    def __init__(self, db):
        self.db = db
        if (db.in_transaction or db.isolation_level is None
                or getattr(db, "autocommit", -1) != getattr(sqlite3, "LEGACY_TRANSACTION_CONTROL", -1)):
            raise ValueError("A dedicated transactional connection is required")
        db.execute("""CREATE TABLE IF NOT EXISTS demo_review (
            item TEXT PRIMARY KEY, edition TEXT UNIQUE NOT NULL, fingerprint TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN
              ('pending','test_accepted','test_declined','cancelled')))""")

    def pending(self):
        return tuple(r[0] for r in self.db.execute(
            "SELECT item FROM demo_review WHERE state='pending' ORDER BY item"))

    def _begin(self):
        if self.db.in_transaction:
            raise ValueError("Unexpected transaction")
        self.db.execute("BEGIN IMMEDIATE")

    def stage(self, case, draft, *, previous=None):
        fingerprint = _digest(case, draft)
        if previous is not None and not _valid(previous):
            raise ValueError("Invalid previous edition")
        self._begin()
        with self.db:
            saved = self.db.execute("SELECT edition,fingerprint FROM demo_review WHERE item=?",
                                    (case,)).fetchone()
            if saved and saved[1] == fingerprint:
                return saved[0]  # Idempotent retry, including a lost response.
            if previous != (saved[0] if saved else None):
                raise ValueError("Stale revision")
            edition = token_hex(32)
            self.db.execute("""INSERT INTO demo_review VALUES(?,?,?,'pending')
                ON CONFLICT(item) DO UPDATE SET edition=excluded.edition,
                fingerprint=excluded.fingerprint, state='pending'""", (case, edition, fingerprint))
            return edition

    def status(self, case, edition, draft):
        if not _valid(edition):
            raise ValueError("Invalid edition")
        row = self.db.execute("""SELECT state FROM demo_review
            WHERE item=? AND edition=? AND fingerprint=?""",
            (case, edition, _digest(case, draft))).fetchone()
        if not row:
            raise ValueError("Stale or changed draft")
        return row[0]

    def simulate(self, case, edition, draft, decision):
        choices = {"accept": "test_accepted", "decline": "test_declined", "cancel": "cancelled"}
        if type(decision) is not str or decision not in choices:
            raise ValueError("Unknown simulation")
        self._begin()
        with self.db:
            current = self.status(case, edition, draft)
            if current == choices[decision]:
                return
            if current != "pending" and decision != "cancel":
                raise ValueError("Test decision already recorded")
            self.db.execute("UPDATE demo_review SET state=? WHERE item=? AND edition=?",
                            (choices[decision], case, edition))
