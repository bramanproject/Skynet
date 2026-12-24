"""Offline second opinion for audit 18. Only the packet may leave the examiner.

The operator verifies identities, current assignment and Git SHA, screens the
criterion and artifacts for hints and personal data, and checks examples locally.
A receipt records an opinion, never authorizes action. No provider calls here.
"""
import hashlib
import json
import re
import secrets
import sqlite3

from .review_pair import ReviewPlan


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _text(value, maximum):
    return type(value) is str and 0 < len(value.strip()) and len(value) <= maximum


def _binding(sha, criterion, items, plan, identities):
    if (type(sha) is not str or not re.fullmatch("[a-f0-9]{40}", sha)
            or not _text(criterion, 3000) or type(items) is not dict
            or not 2 <= len(items) <= 64
            or any(type(k) is not str or not re.fullmatch("[a-zA-Z0-9_-]{1,100}", k)
                   or not _text(v, 30000) for k, v in items.items())
            or len(set(items.values())) != len(items)):
        raise ValueError("Invalid review material")
    if (type(plan) is not ReviewPlan or type(identities) is not dict
            or any(type(k) is not int for k in identities)
            or any(type(k) is not int or k not in identities
                   for k in (plan.author, plan.reviewer))):
        raise ValueError("Missing assignment")
    author, assigned = identities[plan.author], identities[plan.reviewer]
    if (not all(_text(s, 128) and s.strip() == s for s in (author, assigned))
            or author.casefold() == assigned.casefold()):
        raise ValueError("Independent identities required")
    return _digest([sha, criterion, items, plan.author, plan.reviewer, author, assigned])


def _ticket(binding, mapping):
    return _digest([binding, list(mapping.items())])[:32]


def _recover(uid, binding, saved, items):
    mapping = json.loads(saved)
    if (type(mapping) is not dict or _ticket(binding, mapping) != uid
            or sorted(mapping.values()) != sorted(items)):
        raise ValueError("Damaged assignment")
    return mapping


def _check_connection(db):
    """The review must own its transaction and commit before reporting success."""
    if (db.in_transaction or db.isolation_level is None
            or getattr(db, "autocommit", -1)
            != getattr(sqlite3, "LEGACY_TRANSACTION_CONTROL", -1)):
        raise ValueError("Expected an idle legacy SQLite connection")


def begin(db, sha, criterion, items, plan, identities):
    """Use an isolated examiner database and one fixed assignment per review."""
    _check_connection(db)
    binding = _binding(sha, criterion, items, plan, identities)
    order = list(items)
    secrets.SystemRandom().shuffle(order)
    mapping = {secrets.token_hex(12): k for k in order}
    db.execute("""CREATE TABLE IF NOT EXISTS critiques(
        id TEXT PRIMARY KEY, binding TEXT UNIQUE NOT NULL,
        mapping TEXT NOT NULL, receipt TEXT)""")
    with db:
        db.execute("""INSERT INTO critiques VALUES (?,?,?,NULL)
                      ON CONFLICT(binding) DO NOTHING""",
                   (_ticket(binding, mapping), binding, json.dumps(mapping)))
        uid, saved, receipt = db.execute(
            "SELECT id,mapping,receipt FROM critiques WHERE binding=?", (binding,)).fetchone()
        if receipt is not None:
            raise ValueError("Closed review")
    mapping = _recover(uid, binding, saved, items)
    return dict(id=uid, criterion=criterion,
                artifacts={label: items[key] for label, key in mapping.items()})


def stop(db, uid):
    _check_connection(db)
    with db:
        return db.execute("""UPDATE critiques SET receipt='cancelled'
                             WHERE id=? AND receipt IS NULL""", (uid,)).rowcount == 1


def _decision(entry):
    if (type(entry) is not dict or set(entry) != {"verdict", "reason", "example"}
            or entry["verdict"] not in ("pass", "fail")
            or not all(_text(entry[k], 1500) and len(entry[k].strip()) >= 8
                       for k in ("reason", "example"))
            or entry["reason"].strip() == entry["example"].strip()):
        raise ValueError("Missing critique evidence")
    return entry["verdict"] == "pass"


def finish(db, sha, criterion, items, plan, identities, *, reviewer, reply):
    """Re-read original material and authenticate reviewer before calling.

    Exact replay returns the same decisions for idempotent recording in audit 19.
    """
    _check_connection(db)
    binding = _binding(sha, criterion, items, plan, identities)
    if (reviewer != identities[plan.reviewer] or type(reply) is not dict
            or set(reply) != {"id", "results"} or not _text(reply["id"], 32)
            or type(reply["results"]) is not dict):
        raise ValueError("Invalid reply or reviewer")
    with db:
        row = db.execute("SELECT mapping FROM critiques WHERE id=? AND binding=?",
                         (reply["id"], binding)).fetchone()
        if not row:
            raise ValueError("Unknown or stale review")
        mapping = _recover(reply["id"], binding, row[0], items)
        if reply["results"].keys() != mapping.keys():
            raise ValueError("Incomplete review")
        decisions = {key: _decision(reply["results"][label]) for label, key in mapping.items()}
        digest = _digest(reply)
        if db.execute("""UPDATE critiques SET receipt=? WHERE id=? AND binding=?
                         AND (receipt IS NULL OR receipt=?)""",
                      (digest, reply["id"], binding, digest)).rowcount != 1:
            raise ValueError("Cancelled or conflicting reply")
    return decisions
