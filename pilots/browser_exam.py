"""Ten fixed, local browser exercises. No input URLs, login, submission or billing.

Use a dedicated SQLite file and the verified source revision. The controller
reopens the same exam after a restart. A claim survives a crash and requires
explicit retirement by the operator before *other* cases may run. A cancelled
exam stops between exercises. The report never contains form contents.
"""
from contextlib import contextmanager
import re

from . import browser_desk as desk, form_file, form_workspace, profile_demo
from . import release_tabs, screen_match, tab_navigation

CASES = ("crm", "release", "visual", "tabs", "duet", "attachment",
         "invoices", "recovery", "isolation", "handoff")


def fixture(call, element, folder, case):
    if case == "visual":
        return screen_match.inspect_fixture(call, element, folder)
    if case == "attachment":
        return form_file.run(call, element, folder)
    if case == "duet":
        return release_tabs.run(call, element, folder, True)
    if case != "tabs":
        raise ValueError("Invalid local fixture")
    listing, card = folder / "list.html", folder / "card.html"
    policy = '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; form-action \'none\'">'
    listing.write_text(policy + '<input id="query"><a id="open" href="card.html" '
                       'target="_blank" rel="noopener">017</a>', encoding="utf-8")
    card.write_text(policy + '<p id="number">017</p>', encoding="utf-8")
    call("POST", "/url", {"url": listing.as_uri()})
    return tab_navigation.visit(call, element, listing.as_uri(), card.as_uri())


def _exercise(case, note):
    if case in ("crm", "release"):
        return form_workspace.exercise(case) == dict(
            form=case, fields=1 if case == "crm" else 3,
            controls=3 if case == "crm" else 4, verified=True)
    if case in ("visual", "attachment", "duet", "tabs"):
        return desk._session("browser-exam", batch_data=case)
    if case in ("invoices", "recovery"):
        recovered = case == "recovery"
        run = desk.inspect_recovery if recovered else desk.inspect_invoices
        first, repeat = run(note)
        return (first == dict(checked=2 if recovered else 3, invalid=1, failed=0,
                              existing=1 if recovered else 0)
                and repeat == dict(checked=0, invalid=1, failed=0, existing=3))
    if case == "isolation":
        return profile_demo.isolation()
    if case == "handoff":
        return profile_demo.handoff(note)
    raise ValueError("Unknown case")


@contextmanager
def _write(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


def _rows(db, sha):
    rows = db.execute("""SELECT name, state, handoff, repeat, restart, sha
                         FROM browser_cases ORDER BY rowid""").fetchall()
    if (type(sha) is not str or not re.fullmatch("[a-f0-9]{40}", sha)
            or tuple(row[0] for row in rows) != CASES or any(row[5] != sha for row in rows)):
        raise ValueError("Incomplete or stale exam")
    for _, state, handoff, repeat, restart, _ in rows:
        if (state not in ("queued", "running", "passed", "failed", "cancelled", "interrupted")
                or any(type(n) is not int or n < 0 for n in (handoff, repeat, restart))
                or (state in ("queued", "cancelled") and (handoff or repeat or restart))):
            raise ValueError("Damaged exam journal")
    return rows


def start(db, sha):
    """One file per exam. Never use initialization for recovery."""
    with _write(db):
        db.execute("""CREATE TABLE browser_cases(
            name TEXT PRIMARY KEY, sha TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'queued'
            CHECK(state IN ('queued','running','passed','failed','cancelled','interrupted')),
            handoff INTEGER NOT NULL DEFAULT 0, repeat INTEGER NOT NULL DEFAULT 0,
            restart INTEGER NOT NULL DEFAULT 0)""")
        db.executemany("INSERT INTO browser_cases(name,sha) VALUES (?,?)",
                       [(case, sha) for case in CASES])
        _rows(db, sha)


def report(db, sha):
    return [dict(case=name, state=state, handoffs=handoff, repeats=repeat, restarts=restart)
            for name, state, handoff, repeat, restart, _ in _rows(db, sha)]


def cancel(db, sha):
    with _write(db):
        _rows(db, sha)
        db.execute("UPDATE browser_cases SET state='cancelled' WHERE state='queued'")


def retire(db, sha, case):
    """Operator only, after stopping an interrupted worker. Never requeue it."""
    with _write(db):
        _rows(db, sha)
        return db.execute("""UPDATE browser_cases SET state='interrupted'
                             WHERE state='running' AND name=?""", (case,)).rowcount == 1


def _note(db, sha, case, event):
    if event not in ("handoff", "repeat", "restart"):
        raise ValueError("Unexpected observation")
    with _write(db):
        if db.execute("""UPDATE browser_cases SET handoff=handoff+?, repeat=repeat+?,
                         restart=restart+? WHERE name=? AND sha=? AND state='running'""",
                      (event=="handoff", event=="repeat", event=="restart", case, sha)).rowcount != 1:
            raise ValueError("No active observation")


def run(db, sha):
    """No automatic retry, including after a lost result. Keep all ten outcomes."""
    while True:
        with _write(db):
            rows = _rows(db, sha)
            if any(row[1] == "running" for row in rows):
                raise ValueError("Active or uncertain case")
            case = next((row[0] for row in rows if row[1] == "queued"), None)
            if case is None:
                return report(db, sha)
            db.execute("UPDATE browser_cases SET state='running' WHERE name=?", (case,))
        try:
            passed = _exercise(case, lambda event: _note(db, sha, case, event)) is True
        except Exception:
            passed = False
        with _write(db):
            if db.execute("""UPDATE browser_cases SET state=?
                             WHERE name=? AND sha=? AND state='running'""",
                          ("passed" if passed else "failed", case, sha)).rowcount != 1:
                raise ValueError("Retired case")
