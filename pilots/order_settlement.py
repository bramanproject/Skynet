"""Audit 70. Synthetic, confirmed entries for accepted demonstration orders.

A trusted controller supplies the order snapshot and confirmation flags. Each
operation keeps its stable event key across retries. Receipts also have a stable
payment key, even when multiple notifications arrive with different event keys.
This ledger has no customer input, payment transport or access to runtime data.
"""
from concurrent.futures import CancelledError
from contextlib import contextmanager
import re
import sqlite3


def _key(value):
    if type(value) is not str or not re.fullmatch("[a-f0-9]{64}", value):
        raise ValueError("Expected an opaque key")


def _kopecks(amount):
    if type(amount) is not int or not 1 <= amount <= 99_999_999_999:
        raise ValueError("Expected positive integer kopecks")


class Ledger:
    """One dedicated, disposable SQLite database. One connection per worker."""

    def __init__(self, db):
        self.db = db
        with self._write(lambda: False):
            tables = {row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            if tables and tables != {"demo_orders", "demo_entries", "demo_notices"}:
                raise ValueError("Expected a separate rehearsal database")
            if not tables:
                db.execute("CREATE TABLE demo_orders (ticket TEXT PRIMARY KEY, price INTEGER NOT NULL)")
                db.execute("""CREATE TABLE demo_entries (
                    id INTEGER PRIMARY KEY, ticket TEXT NOT NULL REFERENCES demo_orders,
                    kind TEXT NOT NULL, amount INTEGER NOT NULL, payment TEXT)""")
                db.execute("""CREATE UNIQUE INDEX demo_receipts ON demo_entries(payment)
                              WHERE kind='payment'""")
                db.execute("""CREATE TABLE demo_notices (
                    event TEXT PRIMARY KEY, entry INTEGER NOT NULL REFERENCES demo_entries)""")

    def _ready(self):
        if (self.db.in_transaction or self.db.isolation_level is None
                or getattr(self.db, "autocommit", -1) != getattr(sqlite3, "LEGACY_TRANSACTION_CONTROL", -1)):
            raise ValueError("Expected an idle transactional connection")

    @contextmanager
    def _write(self, cancelled):
        if cancelled() is not False:
            raise CancelledError()
        self._ready()
        self.db.execute("BEGIN IMMEDIATE")
        with self.db:
            yield
            if cancelled() is not False:
                raise CancelledError()

    def register(self, order, price, *, accepted, cancelled=lambda: False):
        """Freeze the agreed price once. Acceptance alone contributes no revenue."""
        _key(order)
        _kopecks(price)
        if accepted is not True:
            raise ValueError("Order acceptance required")
        with self._write(cancelled):
            row = self.db.execute("SELECT price FROM demo_orders WHERE ticket=?", (order,)).fetchone()
            if row:
                if row[0] != price:
                    raise ValueError("Conflicting order price")
                return False
            self.db.execute("INSERT INTO demo_orders VALUES (?,?)", (order, price))
            return True

    def _match_receipt(self, order, payment, kind, amount):
        """Return a canonical entry number only for a repeat receipt."""
        row = self.db.execute("""SELECT id,ticket,amount FROM demo_entries
                                 WHERE kind='payment' AND payment=?""", (payment,)).fetchone()
        if row is None and kind == "payment":
            return None
        if not row or row[1] != order:
            raise ValueError("No matching receipt for this order")
        if kind == "payment":
            if row[2] != amount:
                raise ValueError("Conflicting receipt amount")
            return row[0]
        if kind == "refund":
            refunded, = self.db.execute("""SELECT COALESCE(SUM(amount),0) FROM demo_entries
                                          WHERE kind='refund' AND payment=?""", (payment,)).fetchone()
            if amount > row[2] - refunded:
                raise ValueError("Refund exceeds the remaining receipt")
        return None

    def record(self, order, event, kind, amount, *, confirmed, payment=None, cancelled=lambda: False):
        """Post once. Refunds require their original receipt. Fees may name one."""
        _key(order)
        _key(event)
        _kopecks(amount)
        if (confirmed is not True or type(kind) is not str
                or kind not in ("payment", "refund", "fee", "cost")
                or (kind == "cost" and payment is not None)):
            raise ValueError("Invalid or unconfirmed entry")
        if kind in ("payment", "refund") or payment is not None:
            _key(payment)
        with self._write(cancelled):
            if not self.db.execute("SELECT 1 FROM demo_orders WHERE ticket=?", (order,)).fetchone():
                raise ValueError("Unknown order")
            values = (order, kind, amount, payment)
            seen = self.db.execute("""SELECT ticket,kind,amount,payment FROM demo_entries
                                     JOIN demo_notices ON entry=id WHERE event=?""", (event,)).fetchone()
            if seen:
                if tuple(seen) != values:
                    raise ValueError("Conflicting event retry")
                return False
            entry = self._match_receipt(order, payment, kind, amount) if payment else None
            created = entry is None
            if created:
                entry = self.db.execute("""INSERT INTO demo_entries(ticket,kind,amount,payment)
                                           VALUES (?,?,?,?)""", values).lastrowid
            # Remember every notification key, even for the same underlying receipt.
            self.db.execute("INSERT INTO demo_notices VALUES (?,?)", (event, entry))
            return created

    def summary(self, order):
        """Posted net before taxes. Missing future costs or receipts are not forecast."""
        _key(order)
        self._ready()
        rows = self.db.execute("""SELECT price,kind,COUNT(id),SUM(amount) FROM demo_orders
                                  LEFT JOIN demo_entries USING(ticket)
                                  WHERE ticket=? GROUP BY price,kind""", (order,)).fetchall()
        if not rows:
            raise ValueError("Unknown order")
        totals = {kind: amount for _, kind, _, amount in rows}
        received, refunded = totals.get("payment", 0), totals.get("refund", 0)
        fee, cost = totals.get("fee", 0), totals.get("cost", 0)
        proceeds = received - refunded
        return dict(price=rows[0][0], received=received, refunded=refunded, fee=fee,
                    cost=cost, proceeds=proceeds, net=proceeds - fee - cost,
                    events=sum(count for _, _, count, _ in rows))
