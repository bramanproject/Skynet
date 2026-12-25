"""Audit 28–29. Offline controller for the fixed release form, no browser actions.

An authenticated host supplies the approved profile, verified version, fresh
observations and explicit owner resolution. Never accept grants or resolutions
from a web page. Store only control and grant metadata, never cookies or form text.
Use a trusted local SQLite file and a dedicated connection per operation.
"""
from contextlib import contextmanager
from hashlib import sha256
import json
import re
import secrets
import time

from .release_resume import resume


# Trusted host clock and a fixed window for a temporary local demo only.
DEMO_SECONDS = 900


class Expired(ValueError):
    """Expiry is terminal, even if the host clock later moves backwards."""


def _scope(profile, generation):
    if (type(profile) is not int or profile not in (1, 2)
            or type(generation) is not str or not re.fullmatch("[0-9a-f]{32}", generation)):
        raise ValueError("Invalid demo profile")


@contextmanager
def _lock(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("COMMIT")
    except Expired:
        # _current is the first operation inside each guarded transaction.
        db.execute("COMMIT")
        raise
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


def _receipt(*values):
    """Detect mixed or truncated fields in trusted storage, not a forged database."""
    return sha256(json.dumps(values, separators=(",", ":")).encode()).hexdigest()


def _save(db, profile, index, waiting=None, ticket=None):
    generation, sha, duet, issued, until = db.execute(
        "SELECT generation,sha,duet,issued,until_ns FROM demo_profiles WHERE profile=?", (profile,)
    ).fetchone()
    receipt = _receipt(profile, generation, sha, duet, index, waiting, ticket, issued, until)
    db.execute("""UPDATE demo_profiles SET position=?,waiting=?,ticket=?
                  WHERE profile=?""", (index, waiting, ticket, profile))
    # Atomic, but stored independently of the recoverable profile snapshot.
    db.execute("INSERT OR REPLACE INTO demo_latest VALUES (?,?,0)", (profile, receipt))


def enroll(db, profile, sha, *, duet):
    """Explicit new grant only. No replacement of an active or suspended grant."""
    generation = secrets.token_hex(16)
    _scope(profile, generation)
    if type(sha) is not str or not re.fullmatch("[a-f0-9]{40}", sha) or type(duet) is not bool:
        raise ValueError("Invalid demo version or mode")
    with _lock(db):
        db.execute("""CREATE TABLE IF NOT EXISTS demo_profiles(
            profile INTEGER PRIMARY KEY, generation TEXT UNIQUE NOT NULL,
            sha TEXT NOT NULL, duet INTEGER NOT NULL, position INTEGER NOT NULL,
            waiting TEXT, ticket TEXT, issued INTEGER NOT NULL, until_ns INTEGER NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS demo_latest(
            profile INTEGER PRIMARY KEY, receipt TEXT NOT NULL, closed INTEGER NOT NULL)""")
        now = time.time_ns()
        if not db.execute("INSERT OR IGNORE INTO demo_profiles VALUES (?,?,?,?,0,NULL,NULL,?,?)",
                          (profile, generation, sha, duet, now, now + DEMO_SECONDS * 10**9)).rowcount:
            raise ValueError("Revoke existing profile first")
        _save(db, profile, 0)
    return generation


def revoke(db, profile, generation):
    _scope(profile, generation)
    with _lock(db):
        removed = db.execute("DELETE FROM demo_profiles WHERE profile=? AND generation=?",
                             (profile, generation)).rowcount == 1
        if removed:
            db.execute("DELETE FROM demo_latest WHERE profile=?", (profile,))
        return removed


def _current(db, profile, generation, sha):
    _scope(profile, generation)
    row = db.execute("""SELECT duet,position,waiting,ticket,sha,receipt,issued,until_ns,closed
                        FROM demo_profiles
                        JOIN demo_latest USING(profile) WHERE profile=? AND generation=?""", (profile, generation)).fetchone()
    if not row or type(sha) is not str or sha != row[4]:
        raise ValueError("Stale or revoked demo")
    mode, index, waiting, ticket, _, receipt, issued, until, closed = row
    order = ("track", "duet", "guest", "preview") if mode else ("track", "preview")
    if (type(mode) is not int or mode not in (0, 1) or type(index) is not int or not 0 <= index <= len(order)
            or waiting not in (None, "confirmation", "captcha")
            or (waiting is None) != (ticket is None)
            or (ticket is not None and (type(ticket) is not str
                                         or not re.fullmatch("[a-f0-9]{32}", ticket)))
            or type(issued) is not int or type(until) is not int or closed not in (0, 1)
            or until - issued != DEMO_SECONDS * 10**9
            or receipt != _receipt(profile, generation, sha, mode, index, waiting, ticket, issued, until)):
        raise ValueError("Damaged demo checkpoint")
    if closed or not issued <= time.time_ns() < until:
        db.execute("UPDATE demo_latest SET closed=1 WHERE profile=?", (profile,))
        raise Expired("Expired demo grant")
    return bool(mode), order, index, ticket


def live(db, profile, generation, sha):
    """Validate lifetime before observing the fixed demo, including during a pause."""
    with _lock(db):
        _current(db, profile, generation, sha)


def authorized(db, profile, generation, sha):
    """Check immediately before opening the demo. Never restore a suspended profile."""
    with _lock(db):
        if _current(db, profile, generation, sha)[3] is not None:
            raise ValueError("Profile awaiting owner")


def pause(db, profile, generation, sha, reason):
    """A challenge can only stop the rehearsal. Replays preserve its ticket."""
    if type(reason) is not str or reason not in ("confirmation", "captcha"):
        raise ValueError("Unknown handoff")
    with _lock(db):
        _, _, index, ticket = _current(db, profile, generation, sha)
        if ticket is not None:
            prior = db.execute("SELECT waiting FROM demo_profiles WHERE profile=?", (profile,)).fetchone()
            if prior[0] == reason:
                return ticket
        ticket = secrets.token_hex(16)
        _save(db, profile, index, reason, ticket)
        return ticket


def inspect(db, profile, generation, sha, state, *, pending, challenge_clear,
            owner_ticket=None, owner_verified=False, verified_control=None):
    """Suggest the next step only. Record a single observed change after readback.

    'pending' must be cleared by the host after reconciling any uncertain action.
    A verified owner handoff cannot also move the journal forward. Recheck the
    grant immediately before any separate action. No automatic CAPTCHA solving.
    """
    with _lock(db):
        duet, order, index, ticket = _current(db, profile, generation, sha)
        if challenge_clear is not True:
            if ticket is None:
                _save(db, profile, index, "confirmation", secrets.token_hex(16))
        else:
            return _inspect_clear(db, profile, duet, order, index, ticket, state,
                                  pending, owner_ticket, owner_verified, verified_control)
    # Raise after commit. An observed challenge must outlive the caller's retry.
    raise ValueError("Owner handoff required")


def _inspect_clear(db, profile, duet, order, index, ticket, state,
                   pending, owner_ticket, owner_verified, verified_control):
    if (owner_verified is not (ticket is not None)
            or ticket != owner_ticket
            or (ticket is not None and (type(owner_ticket) is not str
                                        or verified_control is not None))):
        raise ValueError("Owner handoff required or stale")
    if verified_control is not None:
        if (type(verified_control) is not str or index == len(order)
                or verified_control != order[index]):
            raise ValueError("Unverified transition")
        index += 1
    suggestion = resume(state, duet=duet, confirmed=order[:index], pending=pending)
    _save(db, profile, index)
    return suggestion
