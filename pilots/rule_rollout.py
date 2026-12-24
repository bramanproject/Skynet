"""Offline rehearsal for one Q1 rule. Use a dedicated disposable SQLite DB.

The controller supplies an independent, trusted (reviewed SHA, rule SHA256)
pair and labelled exams. Nothing here authenticates reviewers or runs code.
The slot stays unavailable between staging and post-restart verification.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
import re

from .quantity_rule import replay


@dataclass(frozen=True)
class Snapshot:
    generation: int
    sha: str
    digest: str


def digest(record):
    if type(record) is not str or len(record) > 19 or not record.isascii():
        raise ValueError("Invalid rule bytes")
    return sha256(record.encode("ascii")).hexdigest()


def _inputs(samples):
    """Fingerprint validated inputs without labels or dictionary ordering."""
    return sorted(sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
                  for row, _ in samples)


def _revision(sha):
    if type(sha) is not str or not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("Expected full revision")


def _review(sha, approved):
    _revision(sha)
    if (type(approved) is not tuple or len(approved) != 2
            or not all(type(x) is str for x in approved) or approved[0] != sha
            or not re.fullmatch("[0-9a-f]{64}", approved[1])):
        raise ValueError("Review does not match revision")
    return approved[1]


@contextmanager
def _atomic(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("COMMIT")
    except BaseException:
        db.execute("ROLLBACK")
        raise


def initialize(db, sha, record, control):
    fingerprint = digest(record)
    _revision(sha)
    if replay(record, control).rule is None:
        raise ValueError("Unverified baseline")
    with _atomic(db):
        db.execute("""CREATE TABLE rule_slot (
            id INTEGER PRIMARY KEY CHECK(id=1), generation INTEGER, sha TEXT,
            digest TEXT, record TEXT, pending INTEGER)""")
        db.execute("""CREATE TABLE rule_trials (
            sha TEXT PRIMARY KEY, digest TEXT, generation INTEGER, prior_sha TEXT,
            prior_digest TEXT, smoke TEXT, backup TEXT, status TEXT)""")
        db.execute("INSERT INTO rule_slot VALUES(1,0,?,?,?,0)", (sha, fingerprint, record))


def current(db):
    row = db.execute("SELECT generation,sha,digest,record FROM rule_slot WHERE id=1 AND pending=0").fetchone()
    if not row or digest(row[3]) != row[2]:
        raise ValueError("Slot unavailable")
    return Snapshot(*row[:3])


def _trial(db, base, sha, fingerprint):
    row = db.execute("SELECT digest,generation,prior_sha,prior_digest,smoke,backup,status "
                     "FROM rule_trials WHERE sha=?", (sha,)).fetchone()
    if row and (row[0] != fingerprint or Snapshot(*row[1:4]) != base):
        raise ValueError("Revision already bound to different inputs")
    return row


def stage(db, base, sha, record, *, approved, smoke, recovery):
    """Take the backup and install offline in one transaction, once per revision."""
    fingerprint = _review(sha, approved)
    if digest(record) != fingerprint or replay(record, smoke).rule is None:
        raise ValueError("Candidate mismatch")
    with _atomic(db):
        prior = _trial(db, base, sha, fingerprint)
        if prior:
            if _inputs(smoke) != json.loads(prior[-3]):
                raise ValueError("Changed smoke inputs")
            return prior[-1]
        if current(db) != base or base.sha == sha:
            raise ValueError("Stale base")
        backup, = db.execute("SELECT record FROM rule_slot WHERE id=1").fetchone()
        if replay(backup, recovery).rule is None:
            raise ValueError("Unverified backup")
        db.execute("INSERT INTO rule_trials VALUES(?,?,?,?,?,?,?,'staged')",
                   (sha, fingerprint, base.generation, base.sha, base.digest, json.dumps(_inputs(smoke)), backup))
        db.execute("UPDATE rule_slot SET sha=?,digest=?,record=?,pending=1 WHERE id=1",
                   (sha, fingerprint, record))
        return "staged"


def finish(db, base, sha, *, approved, checks, recovery):
    """Check actual staged bytes with fresh exams. None cancels and restores."""
    fingerprint = _review(sha, approved)
    with _atomic(db):
        trial = _trial(db, base, sha, fingerprint)
        if not trial:
            raise ValueError("Unknown revision")
        if trial[-1] != "staged":
            return trial[-1]
        row = db.execute("SELECT record FROM rule_slot WHERE id=1 AND pending=1 "
                         "AND generation=? AND sha=? AND digest=?",
                         (base.generation, sha, fingerprint)).fetchone()
        if not row:
            raise ValueError("Staging state changed")
        try:
            valid = (checks is not None and digest(row[0]) == fingerprint
                     and replay(row[0], checks).rule is not None
                     and set(_inputs(checks)).isdisjoint(json.loads(trial[-3])))
        except ValueError:
            valid = False
        status = "promoted" if valid else "rolled_back"
        if not valid:
            backup = trial[-2]
            if digest(backup) != base.digest or replay(backup, recovery).rule is None:
                raise ValueError("Unverified backup")
            db.execute("UPDATE rule_slot SET sha=?,digest=?,record=? WHERE id=1",
                       (base.sha, base.digest, backup))
        db.execute("UPDATE rule_slot SET generation=generation+1,pending=0 WHERE id=1")
        db.execute("UPDATE rule_trials SET status=? WHERE sha=?", (status, sha))
        return status
