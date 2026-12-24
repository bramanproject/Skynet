"""Audit 17. Durable offline rehearsal, using a trusted, dedicated SQLite file.

The caller supplies stable task and draft fingerprints from outside the trial.
Only a digest, ordered failures and terminal state persist. No API or billing.
"""
from dataclasses import astuple
import hashlib
import json
import re

from .review_pair import plan_review


def trial(db, key, draft_hash, draft, critique, profiles, families, allowance, *,
          failure=None, cancel=False):
    """Return the current proposal. A repeated failure never consumes units twice.

    Use one key per exercise. Failures reference slot numbers, which the planner
    never reuses. A returned proposal is not permission to dispatch a request.
    """
    if (not all(type(x) is str and re.fullmatch("[a-f0-9]{64}", x)
                for x in (key, draft_hash))
            or type(cancel) is not bool or type(profiles) not in (tuple, list)
            or type(families) is not dict or len(profiles) > 64 or len(families) > 64
            or (failure is not None and (type(failure) is not int or cancel))):
        raise ValueError("Invalid trial event")
    args = (draft, critique, tuple(profiles), families.copy(), allowance)
    initial = plan_review(*args, ())
    data = ["review-v1", draft_hash, astuple(draft), astuple(critique),
            sorted(astuple(p) for p in args[2]), sorted(args[3].items()), allowance]
    snapshot = hashlib.sha256(json.dumps(data, separators=(",", ":")).encode()).hexdigest()
    db.execute("BEGIN IMMEDIATE")
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS review_sessions(
                   id TEXT PRIMARY KEY, snapshot TEXT NOT NULL,
                   failed TEXT NOT NULL, cancelled INTEGER NOT NULL)""")
        row = db.execute("SELECT snapshot,failed,cancelled FROM review_sessions WHERE id=?",
                         (key,)).fetchone()
        if row is None:
            if failure is not None:
                raise ValueError("Unknown trial")
            db.execute("INSERT INTO review_sessions VALUES (?,?,'[]',?)", (key, snapshot, cancel))
            proposal = None if cancel else initial
        else:
            if row[0] != snapshot:
                raise ValueError("Changed trial snapshot")
            failures = tuple(json.loads(row[1]))
            if cancel or row[2]:
                if not row[2]:
                    db.execute("UPDATE review_sessions SET cancelled=1 WHERE id=?", (key,))
                proposal = None
            else:
                if failure is not None and failure not in failures:
                    failures += (failure,)
                    db.execute("UPDATE review_sessions SET failed=? WHERE id=?",
                               (json.dumps(failures), key))
                proposal = plan_review(*args, failures)
        db.execute("COMMIT")
        return proposal
    except BaseException:
        db.execute("ROLLBACK")
        raise
