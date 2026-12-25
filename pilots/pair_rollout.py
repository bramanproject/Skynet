"""Audit 49. Two linked Q1 rules, one visible generation in an isolated SQLite DB."""
from hashlib import sha256
import json

from .quantity_rule import replay
from .rule_rollout import _atomic, _inputs, _revision, digest


def fingerprint(pair):
    if type(pair) is not tuple or len(pair) != 2:
        raise ValueError("Expected two rules")
    return sha256("".join(map(digest, pair)).encode()).hexdigest()


def _test(pair, cases):
    # A in the downstream input is computed, never copied from a supplied result.
    if type(cases) not in (list, tuple) or not 2 <= len(cases) <= 64:
        raise ValueError("Missing linked checks")
    first = [(row, mid) for row, mid, extra, end in cases]
    upstream = replay(pair[0], first).rule
    if not upstream or "A" not in pair[1].split(":")[-1]:
        raise ValueError("Invalid dependency")
    second = []
    for row, mid, extra, end in cases:
        if type(extra) is not dict or "A" in extra:
            raise ValueError("Cannot supply computed column")
        second.append((dict(extra, A=upstream(row)), end))
    return [_inputs(rule, batch)["effective"] for rule, batch in zip(pair,(first,second))]


def init(db, pair, controls):
    fingerprint(pair)
    _test(pair, controls)
    with _atomic(db):
        db.execute("CREATE TABLE pair_live(id INTEGER PRIMARY KEY CHECK(id=1), generation INTEGER, rules TEXT, stamp TEXT)")
        db.execute("CREATE TABLE pair_trial(sha TEXT PRIMARY KEY, generation INTEGER, prior TEXT, stamp TEXT, smoke TEXT, status TEXT)")
        db.execute("INSERT INTO pair_live VALUES(1,0,?,?)", (json.dumps(pair), fingerprint(pair)))


def live(db):
    n, raw, stamp = db.execute("SELECT generation,rules,stamp FROM pair_live WHERE id=1").fetchone()
    pair = tuple(json.loads(raw))
    if fingerprint(pair) != stamp:
        raise ValueError("Damaged active pair")
    return n, pair


def stage(db, sha, base, pair, approved, smoke):
    _revision(sha)
    stamp = fingerprint(pair)
    if approved != (sha,stamp):
        raise ValueError("Unapproved pair")
    evidence = json.dumps(_test(pair, smoke))
    binding = (base[0], fingerprint(base[1]), stamp, evidence)
    with _atomic(db):
        row = db.execute("SELECT generation,prior,stamp,smoke,status FROM pair_trial WHERE sha=?", (sha,)).fetchone()
        if row:
            if row[:-1] != binding:
                raise ValueError("Changed trial")
            return row[-1]
        if live(db) != base:
            raise ValueError("Changed generation")
        db.execute("INSERT INTO pair_trial VALUES (?,?,?,?,?,'pending')", (sha,*binding))
        return "pending"


def finish(db, sha, pair, approved, checks):
    """None cancels. A crash before commit leaves both old rules visible."""
    _revision(sha)
    stamp = fingerprint(pair)
    if approved != (sha,stamp):
        raise ValueError("Changed approval")
    with _atomic(db):
        row = db.execute("SELECT generation,prior,smoke,status FROM pair_trial WHERE sha=? AND stamp=?",
                         (sha,stamp)).fetchone()
        if not row:
            raise ValueError("Unknown pair")
        n, prior, smoke, status = row
        if status != "pending":
            return status
        generation, old = live(db)
        if generation != n or fingerprint(old) != prior:
            raise ValueError("Stale trial")
        status = "cancelled"
        if checks is not None:
            try:
                fresh = _test(pair, checks)
                used = json.loads(smoke)
                ok = len(used) == 2 and all(set(a).isdisjoint(b) for a,b in zip(fresh,used))
            except (ValueError, TypeError, KeyError):
                ok = False
            status = "promoted" if ok else "rejected"
            if ok:
                db.execute("UPDATE pair_live SET generation=generation+1,rules=?,stamp=? WHERE id=1",
                           (json.dumps(pair),stamp))
        db.execute("UPDATE pair_trial SET status=? WHERE sha=?", (status,sha))
        return status
