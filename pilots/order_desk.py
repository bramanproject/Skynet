"""Offline controller for a checked CRM order. Never bind this test database to a server.

The controller authenticates each caller outside this module. Only the public
response crosses that boundary. No account identifiers or delivery controls
are accepted in client messages. No mail, operator access, or live payments.
"""
from concurrent.futures import CancelledError
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
import re
import sqlite3

from .offer_delivery import Brief, prepare, snapshot
from .project_files import _valid_id


def _key(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value)


def _request(request, text):
    if (not _valid_id(request) or type(text) is not str or not text.strip()
            or len(text) > 1000 or any(ord(c) < 32 and c != "\n" for c in text)):
        raise ValueError("Invalid message")
    text.encode("utf-8")


def _edition(version, digest):
    if type(version) is not int or not 1 <= version <= 10 or not _key(digest):
        raise ValueError("Expected a specific delivery")


@dataclass(slots=True)
class _Cursor:
    # Internal snapshot boundary. Never put the shared sequence in a response.
    through: int | None = None


@dataclass(frozen=True, slots=True)
class _Client:
    """Controller-side projection of a single authenticated session."""
    _desk: object
    _principal: str
    _order: str
    _cursor: _Cursor = field(default_factory=_Cursor, init=False, compare=False)

    def view(self, page=0):
        """Page zero refreshes the history window. Earlier pages keep its boundary."""
        if type(page) is not int or not 0 <= page <= 10**6:
            raise ValueError("Invalid history page")
        return self._desk._view(self._principal, self._order, page, self._cursor)

    def page(self, page=0):
        from .client_page import render
        return render(self.view(page))

    def comment(self, request, text):
        _request(request, text)
        return self._desk._post(self._principal, self._order, request, "client", text)

    def revise(self, request, version, digest, text):
        _request(request, text)
        _edition(version, digest)
        return self._desk._post(self._principal, self._order, request, "revise", text, version, digest)

    def accept(self, request, version, digest):
        _request(request, "accept")
        _edition(version, digest)
        return self._desk._post(self._principal, self._order, request, "accept", "", version, digest)

    def receive(self, version):
        """Local read of the previously staged bytes. Does not initiate transfer."""
        if type(version) is not int or not 1 <= version <= 10:
            raise ValueError("Invalid version")
        with self._desk._transaction() as db:
            self._desk._case(self._order, self._principal)
            return _archive(db, self._order, version)[0]


def _archive(db, order, version):
    row = db.execute("SELECT payload, digest FROM desk_files WHERE job=? AND edition=?",
                     (order, version)).fetchone()
    if not row or type(row[0]) is not bytes or sha256(row[0]).hexdigest() != row[1]:
        raise ValueError("Missing or changed archive")
    return row


class OrderDesk:
    """One project per order, a dedicated local connection per controller thread."""

    def __init__(self, db):
        self._db = db
        with self._transaction():
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables and tables != {"desk_orders", "desk_messages", "desk_files"}:
                raise ValueError("Expected a dedicated demo database")
            db.execute("""CREATE TABLE IF NOT EXISTS desk_orders(
                job TEXT PRIMARY KEY, project TEXT UNIQUE NOT NULL, principal TEXT NOT NULL,
                price INTEGER, revisions INTEGER, hours INTEGER, state TEXT,
                edition INTEGER DEFAULT 0, revoked INTEGER DEFAULT 0)""")
            db.execute("""CREATE TABLE IF NOT EXISTS desk_messages(
                sequence INTEGER PRIMARY KEY, job TEXT, origin TEXT, request TEXT,
                kind TEXT, body TEXT, edition INTEGER, digest TEXT,
                UNIQUE(job,origin,request))""")
            db.execute("""CREATE TABLE IF NOT EXISTS desk_files(
                job TEXT, edition INTEGER, pin TEXT UNIQUE, payload BLOB, digest TEXT,
                PRIMARY KEY(job,edition))""")

    @contextmanager
    def _transaction(self):
        if (self._db.in_transaction or self._db.isolation_level is None
                or getattr(self._db, "autocommit", -1) != getattr(sqlite3, "LEGACY_TRANSACTION_CONTROL", -1)):
            raise ValueError("Busy connection")
        self._db.execute("BEGIN IMMEDIATE")
        with self._db:
            yield self._db

    def open(self, order, project, principal, *, price, revisions, hours):
        if (not _key(order) or not _valid_id(project) or not _key(principal)
                or any(type(v) is not int or not lo <= v <= hi for v, lo, hi in (
                    (price, 1, 99_999_999_999), (revisions, 0, 9), (hours, 1, 720)))):
            raise ValueError("Invalid terms")
        values = (order, project, principal, price, revisions, hours)
        with self._transaction() as db:
            old = db.execute("""SELECT job,project,principal,price,revisions,hours
                FROM desk_orders WHERE job=? OR project=?""", (order, project)).fetchone()
            if old:
                if tuple(old) != values:
                    raise ValueError("Order or project already assigned")
                return False
            db.execute("""INSERT INTO desk_orders(job,project,principal,price,revisions,hours,state)
                       VALUES(?,?,?,?,?,?,'working')""", values)
            return True

    def revoke(self, order):
        if not _key(order):
            raise ValueError("Invalid order")
        with self._transaction() as db:
            return db.execute("UPDATE desk_orders SET revoked=1 WHERE job=? AND revoked=0",
                              (order,)).rowcount == 1

    def _case(self, order, principal=None):
        if not _key(order) or (principal is not None and not _key(principal)):
            raise PermissionError("No access")
        row = self._db.execute("""SELECT project,price,revisions,hours,state,edition,principal
            FROM desk_orders WHERE job=? AND revoked=0""", (order,)).fetchone()
        if not row or (principal is not None and principal != row[-1]):
            raise PermissionError("No access")
        return row[:-1]

    def client(self, principal, order):
        if not _key(principal):
            raise PermissionError("No access")
        with self._transaction():
            self._case(order, principal)
        return _Client(self, principal, order)

    def reply(self, order, request, text):
        """Only an explicitly client-facing response from the local controller."""
        _request(request, text)
        return self._post(None, order, request, "team", text)

    def _view(self, principal, order, page, cursor):
        with self._transaction() as db:
            _, price, revisions, _, state, version = self._case(order, principal)
            if page == 0 or cursor.through is None:
                cursor.through = db.execute("SELECT COALESCE(MAX(sequence),0) FROM desk_messages "
                                            "WHERE job=?", (order,)).fetchone()[0]
            rows = db.execute("""SELECT kind,edition,body FROM desk_messages
                WHERE job=? AND sequence<=? ORDER BY sequence DESC LIMIT 200 OFFSET ?""",
                (order, cursor.through, 200*page)).fetchall()
            return dict(state=state, price=price, version=version,
                        remaining=revisions - max(0, version - 1) - int(state == "revision"),
                        history=tuple(dict(kind=k, version=v, text=t) for k,v,t in reversed(rows)))

    def _post(self, principal, order, request, kind, text, version=0, digest=""):
        origin = "team" if principal is None else "client"
        with self._transaction() as db:
            _, _, revisions, _, state, current = self._case(order, principal)
            event = (order, origin, request)
            old = db.execute("""SELECT kind,body,edition,digest FROM desk_messages
                              WHERE job=? AND origin=? AND request=?""", event).fetchone()
            if old:
                if tuple(old) != (kind, text, version or old[2], digest):
                    raise ValueError("Conflicting retry")
                return False
            if kind in ("revise", "accept"):
                if (state != "review" or version != current
                        or _archive(db, order, version)[1] != digest):
                    raise ValueError("Not the current delivery")
                if kind == "revise" and current > revisions:
                    raise ValueError("Revision limit reached")
                db.execute("UPDATE desk_orders SET state=? WHERE job=?",
                           ("accepted" if kind == "accept" else "revision", order))
            db.execute("""INSERT INTO desk_messages(job,origin,request,kind,body,edition,digest)
                VALUES(?,?,?,?,?,?,?)""", (*event, kind, text, version or current, digest))
            return True

    def accepted_price(self, order):
        with self._transaction() as db:
            _, price, _, _, state, version = self._case(order)
            if state != "accepted":
                raise ValueError("Order not accepted")
            _archive(db, order, version)
            return price

    def deliver(self, order, store, actor, brief, pin, *, cancelled=lambda: False):
        """Verify the local result outside the transaction. Commit one visible edition."""
        if type(brief) is not Brief or not _key(pin) or type(brief.revision) is not int:
            raise ValueError("Invalid input selection")
        if cancelled() is not False:
            raise CancelledError()
        with self._transaction():
            project = self._case(order)[0]
        if snapshot(store, actor, project, brief) != pin:
            raise ValueError("Changed order inputs")
        with self._transaction() as db:
            if cancelled() is not False:
                raise CancelledError()
            _, price, revisions, hours, state, current = self._case(order)
            v = brief.revision
            if v < 1 or v > revisions + 1:
                raise ValueError("Invalid edition")
            if v <= current:
                old = db.execute("SELECT pin FROM desk_files WHERE job=? AND edition=?",
                                 (order, v)).fetchone()
                if not old or old[0] != pin:
                    raise ValueError("Different inputs for the same edition")
                with store.hold_read(actor, project, brief.table):
                    return dict(created=False, version=v, digest=_archive(db, order, v)[1])
            if state not in ("working", "revision") or v != current + 1:
                raise ValueError("No new delivery requested")
        result = prepare(store, actor, project, brief, pin, cancelled=cancelled)
        if (result["total"], result["revisions"], result["hours"]) != (price, revisions, hours):
            raise ValueError("Changed order terms")
        payload = store.read(actor, project, result["output"])
        digest = sha256(payload).hexdigest()
        if digest != result["draft"].attachment:
            raise ValueError("Changed deliverable")
        if cancelled() is not False:
            raise CancelledError()
        # Lock SQLite first. Check for cancellation after waiting and once more
        # before commit. No user callback or SQL write runs under the grant lock.
        with ExitStack() as grants, self._transaction() as db:
            if cancelled() is not False:
                raise CancelledError()
            case = self._case(order)
            if case != (project, price, revisions, hours, state, current):
                old = db.execute("SELECT pin,digest FROM desk_files WHERE job=? AND edition=?",
                                 (order, v)).fetchone()
                if old and tuple(old) == (pin, digest) and _archive(db, order, v)[0] == payload:
                    grants.enter_context(store.hold_read(actor, project, result["output"]))
                    return dict(created=False, version=v, digest=digest)
                raise ValueError("Order changed while preparing")
            db.execute("INSERT INTO desk_files VALUES (?,?,?,?,?)", (order, v, pin, payload, digest))
            db.execute("""INSERT INTO desk_messages(job,origin,request,kind,body,edition,digest)
                VALUES(?,'system',?,'delivery','',?,?)""", (order, str(v), v, digest))
            db.execute("UPDATE desk_orders SET state='review',edition=? WHERE job=?", (v, order))
            if cancelled() is not False:
                raise CancelledError()
            # ExitStack stays live through the transaction's commit or rollback.
            grants.enter_context(store.hold_read(actor, project, result["output"]))
        return dict(created=True, version=v, digest=digest)
