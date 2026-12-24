"""Offline, two-snapshot review of the planner. No imports of candidate code.

A trusted caller supplies verified Git snapshots and authenticates the reviewer
out of band. Only the anonymous packet goes to that reviewer. Use a dedicated
local SQLite database. The result is evidence for a narrow test, never a release.
"""
import ast
import hashlib
import json
import re
import secrets

from .blind_critique import _check_connection

CRITERION = (
    "For an unchanged graph with string task names, dependencies are plain lists "
    "or tuples. Other iterables must be rejected before consuming any items. "
    "Repeated choose calls must not make a pending dependent ready until all its "
    "direct parents are done. Evaluate each variant separately. Give verdict "
    "pass or fail, reason and a concrete reproducible example for each."
)


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _code(source):
    if type(source) is not str or not 0 < len(source) <= 16384:
        raise ValueError("invalid planner input")
    return ast.parse(source)


def guarded(source):
    """Conservative syntax check for this specific loop, not a proof of behavior."""
    tree = _code(source)
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "expand"]
    if len(functions) != 1:
        return False
    visits = [n for n in functions[0].body if isinstance(n, ast.FunctionDef) and n.name == "visit"]
    if len(visits) != 1:
        return False
    expected = ast.parse("""
if name in order:
    return
if name in path or name not in graph or len(path) >= 32 or len(order)+len(path) >= 128:
    raise ValueError("Invalid dependency")
parents = graph[name]
if type(parents) is not tuple and type(parents) is not list:
    raise ValueError("Expected reusable dependencies")
path.add(name)
frozen = tuple(parents)
for parent in frozen:
    visit(parent)
path.remove(name)
order[name] = frozen
""")
    body = visits[0].body
    return [ast.dump(n) for n in body] == [ast.dump(n) for n in expected.body]


def _bind(pair):
    if (type(pair) is not tuple or len(pair) != 2
            or any(type(entry) is not tuple or len(entry) != 2 for entry in pair)):
        raise ValueError("two versions required")
    bindings = []
    for sha, source in pair:
        if type(sha) is not str or not re.fullmatch("[0-9a-f]{40}", sha):
            raise ValueError("full commit required")
        if type(source) is not str or not 0 < len(source) <= 16384:
            raise ValueError("invalid planner input")
        bindings.append((sha, _digest(source)))
    if any(len(set(column)) != 2 for column in zip(*bindings)):
        raise ValueError("distinct revisions and sources required")
    return _digest(json.dumps([CRITERION, bindings]))


def begin(db, pair, *, author, reviewer):
    """pair = ((base_sha, base_source), (head_sha, head_source)). Order stays local."""
    _check_connection(db)
    if not all(type(s) is str and s.strip() == s and s for s in (author, reviewer)) or (
            author.casefold() == reviewer.casefold()):
        raise ValueError("distinct trusted identities required")
    binding = _bind(pair)
    variants = [ast.unparse(_code(src)) for _, src in pair]
    if variants[0] == variants[1]:
        raise ValueError("identical variants")
    db.execute("""CREATE TABLE IF NOT EXISTS planner_reviews(
        id TEXT PRIMARY KEY, binding TEXT NOT NULL, author TEXT NOT NULL, reviewer TEXT NOT NULL,
        flipped INTEGER NOT NULL, status TEXT NOT NULL, receipt TEXT)""")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS one_live_pair
                  ON planner_reviews(binding) WHERE status!='failed'""")
    with db:
        db.execute("INSERT OR IGNORE INTO planner_reviews VALUES (?,?,?,?,?,'waiting',NULL)",
                   (secrets.token_hex(16), binding, author, reviewer, secrets.randbelow(2)))
        key, writer, assigned, flipped, status = db.execute(
            "SELECT id, author, reviewer, flipped, status FROM planner_reviews WHERE binding=? AND status!='failed'",
            (binding,)).fetchone()
        if status != "waiting":
            raise ValueError("terminal review: " + status)
        if writer != author or assigned != reviewer:
            raise ValueError("close the pending review before reassignment")
    return {"id": key, "criterion": CRITERION, "A": variants[flipped], "B": variants[1-flipped]}


def stop(db, key, *, cancelled=False):
    """Timeout or cancellation retires the ticket. Never reopen it on late delivery."""
    _check_connection(db)
    with db:
        return db.execute("UPDATE planner_reviews SET status=? WHERE id=? AND status='waiting'",
                          ("cancelled" if cancelled else "failed", key)).rowcount == 1


def _valid(item):
    return (type(item) is dict and set(item) == {"verdict", "reason", "example"}
            and item["verdict"] in ("pass", "fail")
            and all(type(v) is str and 12 <= len(v.strip()) <= 1500 and len(set(v.strip())) >= 5
                    for v in (item["reason"], item["example"]))
            and item["reason"].strip() != item["example"].strip())


def finish(db, pair, *, reviewer, reply):
    """Re-read both snapshots before calling. Fail closed on drift or disagreement."""
    _check_connection(db)
    if type(reply) is not dict or set(reply) != {"id", "A", "B"} or type(reply["id"]) is not str:
        raise ValueError("invalid packet")
    if not all(_valid(reply[k]) for k in ("A", "B")):
        raise ValueError("missing evidence")
    key = reply["id"]
    row = db.execute("SELECT binding,reviewer,flipped,status,receipt FROM planner_reviews WHERE id=?",
                     (key,)).fetchone()
    if not row or type(reviewer) is not str or row[1] != reviewer:
        raise ValueError("unassigned review")
    if row[0] != _bind(pair):
        raise ValueError("stale snapshot")
    receipt = _digest(json.dumps(reply, sort_keys=True))
    if row[3] != "waiting":
        if row[4] == receipt:
            return "duplicate"
        raise ValueError("closed review")
    base, head = ("B", "A") if row[2] else ("A", "B")
    matched = (reply[base]["verdict"] == "fail" and reply[head]["verdict"] == "pass"
               and not guarded(pair[0][1]) and guarded(pair[1][1]))
    status = "corroborated" if matched else "disagreement"
    with db:
        if db.execute("""UPDATE planner_reviews SET status=?,receipt=?
                        WHERE id=? AND status='waiting'""", (status, receipt, key)).rowcount != 1:
            raise ValueError("concurrent close")
    return status
