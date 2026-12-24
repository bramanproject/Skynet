"""Audit 17. Durable offline rehearsal, using a trusted, dedicated SQLite file.

The caller supplies stable task and draft fingerprints from outside the trial.
Only a digest, ordered failures and terminal state persist. No API or billing.
"""
from dataclasses import astuple
import hashlib
import json
import re

from .review_pair import plan_review


def _prepare(key, draft_hash, draft, critique, profiles, families, allowance, failure, cancel):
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
    return args, initial, snapshot


def trial(db, key, draft_hash, draft, critique, profiles, families, allowance, *,
          failure=None, cancel=False):
    """Return the current proposal. A repeated failure never consumes units twice.

    Use one key per exercise. Failures reference slot numbers, which the planner
    never reuses. A returned proposal is not permission to dispatch a request.
    """
    args, initial, snapshot = _prepare(key, draft_hash, draft, critique, profiles,
                                       families, allowance, failure, cancel)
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

def register_dispatch(db, key, draft_hash, draft, critique, profiles, families, allowance):
    """Enroll an explicitly new simulation once. Never enroll to recover lost data.

    Use a separate store from proposal-only trials. Keep the original draft and
    stable identifiers outside that store. Registration alone issues nothing.
    """
    _, _, snapshot = _prepare(key, draft_hash, draft, critique, profiles, families,
                              allowance, None, False)
    db.execute("BEGIN IMMEDIATE")
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS dispatch_sessions(
            id TEXT PRIMARY KEY, snapshot TEXT NOT NULL, failed TEXT NOT NULL,
            state TEXT NOT NULL, slot INTEGER)""")
        db.execute("""INSERT INTO dispatch_sessions VALUES (?,?,'[]','ready',NULL)
                      ON CONFLICT(id) DO NOTHING""", (key, snapshot))
        if db.execute("SELECT snapshot FROM dispatch_sessions WHERE id=?",
                      (key,)).fetchone()[0] != snapshot:
            raise ValueError("Changed trial snapshot")
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


def dispatch_trial(db, key, draft_hash, draft, critique, profiles, families, allowance,
                   *, receipt=None, cancel=False):
    """Atomically simulate one issue per slot. Missing evidence never causes a retry.

    A trusted simulator supplies (slot, 'accepted' or 'failed'). After a lost
    acknowledgment the caller must reconcile pending, never send it again.
    """
    if receipt is not None and (type(receipt) is not tuple or len(receipt) != 2
            or type(receipt[0]) is not int or type(receipt[1]) is not str
            or receipt[1] not in ("accepted", "failed") or cancel):
        raise ValueError("Invalid observation")
    args, _, snapshot = _prepare(key, draft_hash, draft, critique, profiles, families,
                                 allowance, None, cancel)
    db.execute("BEGIN IMMEDIATE")
    try:
        row = db.execute("SELECT snapshot,failed,state,slot FROM dispatch_sessions WHERE id=?",
                         (key,)).fetchone()
        if not row or row[0] != snapshot:
            raise ValueError("Unknown or changed dispatch")
        _, history, state, slot = row
        failures = json.loads(history)
        if type(failures) is not list:
            raise ValueError("Invalid history")
        plan = plan_review(*args, tuple(failures))
        if state in ("pending", "accepted"):
            valid = plan is not None and plan.reviewer == slot
        elif state == "ready":
            valid = not failures and slot is None
        elif state in ("cancelled", "exhausted"):
            valid = slot is None and (state == "cancelled" or plan is None)
        else:
            valid = False
        if not valid:
            raise ValueError("Invalid dispatch state")

        if cancel and state in ("ready", "pending"):
            state = "cancelled"
        if receipt and state != "cancelled":
            reviewer, verdict = receipt
            if reviewer in failures and verdict == "failed":
                pass  # replay after failover
            elif reviewer == slot and state == "pending":
                if verdict == "failed":
                    failures.append(reviewer)
                    plan = plan_review(*args, tuple(failures))
                    state = "ready"
                else:
                    state = "accepted"
            elif not (reviewer == slot and state == verdict == "accepted"):
                raise ValueError("Unknown or conflicting receipt")
        issued = state == "ready" and plan is not None
        if state == "ready":
            state = "pending" if issued else "exhausted"
        if state in ("cancelled", "exhausted"):
            plan = None
        db.execute("UPDATE dispatch_sessions SET failed=?, state=?, slot=? WHERE id=?",
                   (json.dumps(failures), state, plan.reviewer if plan else None, key))
        db.execute("COMMIT")
        return ("issued" if issued else state), plan
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise
