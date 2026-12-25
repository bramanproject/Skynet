"""Offline Chrome exercises for 28–29. No credentials or real owner actions."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3

from . import browser_desk, profile_checkpoint as pc
from .release_tabs import CARD, FORM, READ, verify_card


# Both profiles use the very same local URL. Only a fixed demo draft may persist.
PAGE = FORM + """
<p id="hold" hidden>Demo operator confirmation required</p>
<script>
const field = document.getElementById('track');
field.value = localStorage.getItem('demo-track') || '';
field.oninput = () => localStorage.setItem('demo-track', field.value);
</script>"""
# Binds the exercise to its local fixture. Git provenance belongs to the exam.
VERSION = sha256((PAGE + CARD).encode()).hexdigest()[:40]


# One DOM snapshot. A visible or missing prompt guard suppresses the form read.
OBSERVE = """
const hold = document.getElementById('hold');
if (!hold || hold.hidden !== true) return [false, null];
return [true, (() => {""" + READ + """})()];
"""


def _require(ok):
    if not ok:
        raise RuntimeError("Unexpected profile rehearsal state")


def _db(root, action, *args, **kw):
    with closing(sqlite3.connect(root / "grants.db")) as db:
        return action(db, *args, **kw)


def check_open(workspace, batch):
    root, grant, _, _ = batch
    _require(workspace == root / grant[1] and not workspace.is_symlink())
    _db(root, pc.authorized, *grant)


def _open(root, grant, scenario, note=None):
    _db(root, pc.authorized, *grant)
    workspace = root / grant[1]
    workspace.mkdir(exist_ok=True)
    return browser_desk._session("audit-profile", workspace,
                                 batch_data=(root, grant, scenario, note))


def _enroll(root, number):
    return number, _db(root, pc.enroll, number, VERSION, duet=False), VERSION


def _setup(root):
    (root / "edit.html").write_text(PAGE, encoding="utf-8")
    (root / "card.html").write_text(CARD, encoding="utf-8")


def isolation():
    """Reopen the first draft after checking a second clean Chrome profile."""
    with browser_desk.BrowserProfile() as path:
        root = Path(path)
        _setup(root)
        first, second = _enroll(root, 1), _enroll(root, 2)
        _require(_open(root, first, "write") is True)
        _require(_open(root, second, "blank") is True)
        _require(_open(root, first, "resume") is True)
        _require(_db(root, pc.revoke, *first[:2]))
        _db(root, pc.authorized, *second)
        try:
            _db(root, pc.authorized, *first)
        except ValueError:
            return True
        raise RuntimeError("Revoked grant survived")


def handoff(note=lambda name: None):
    """Exercise one simulated host decision, without external messages."""
    with browser_desk.BrowserProfile() as path:
        root = Path(path)
        _setup(root)
        return _open(root, _enroll(root, 1), "handoff", note)


def run(driver_call, find, folder, batch):
    root, grant, scenario, note = batch
    _require(scenario in ("write", "blank", "resume", "handoff"))
    # Check each request, including reads after an operator delay. Raising here
    # exits the fixture. The independent session cleanup still closes Chrome.
    def call(method, path, data=None):
        _db(root, pc.live, *grant)
        return driver_call(method, path, data)

    def element(selector):
        _db(root, pc.live, *grant)
        return find(selector)

    _db(root, pc.authorized, *grant)
    main = (root / "edit.html").as_uri()
    origin = call("GET", "/window")
    call("POST", "/url", {"url": main})
    track, preview = element("#track"), element("#preview")

    def script(code):
        _require(call("GET", "/url") == main and call("GET", "/window/handles") == [origin]
                 and element("#track") == track and element("#preview") == preview)
        return call("POST", "/execute/sync", {"script": code, "args": []})

    def inspect(**kwargs):
        clear, state = script(OBSERVE)
        return _db(root, pc.inspect, *grant, state, pending=False,
                   challenge_clear=clear, **kwargs)

    def blocked():
        try:
            inspect()
        except ValueError as error:
            if str(error) not in ("Owner handoff required", "Owner handoff required or stale"):
                raise
            return
        raise RuntimeError("Missing owner confirmation")

    step = inspect()
    if scenario == "resume":
        return step == ("preview", None)
    _require(step == ("track", "Demo"))
    if scenario == "blank":
        return True
    _db(root, pc.authorized, *grant)
    call("POST", track + "/value", {"text": step[1]})
    _require(inspect(verified_control="track") == ("preview", None))
    if scenario == "write":
        return True

    script("document.getElementById('hold').hidden = false")
    blocked()
    ticket = _db(root, pc.pause, *grant, "confirmation")
    note("handoff")
    # Simulate the prompt disappearing. That observation alone cannot resume.
    script("document.getElementById('hold').hidden = true")
    blocked()
    _require(inspect(owner_ticket=ticket, owner_verified=True) == ("preview", None))
    _require(inspect() == ("preview", None))
    _db(root, pc.authorized, *grant)
    call("POST", preview + "/click", {})
    target = (root / "card.html").as_uri() + "?Demo%2F"
    verify_card(call, element, origin, main, target, "Demo/")
    return inspect(verified_control="preview") is None
