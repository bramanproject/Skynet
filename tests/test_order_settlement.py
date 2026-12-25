"""Synthetic order receipts only. All identifiers are invented opaque keys."""
from concurrent.futures import CancelledError, ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from pilots.order_settlement import Ledger
from pilots.quote_variance import Estimate, Observed, compare


ORDER, OTHER, PAYMENT = ("a" * 64, "b" * 64, "c" * 64)


def key(n):
    return f"{n:064x}"


class Settlement(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "rehearsal.sqlite"
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.ledger = Ledger(self.db)
        self.ledger.register(ORDER, 500000, accepted=True)

    def post(self, n, kind, amount, payment=None, **kw):
        return self.ledger.record(ORDER, key(n), kind, amount,
                                  payment=payment, confirmed=True, **kw)

    def test_reconcile_with_independent_partial_receipt_case(self):
        # See test_quote_variance. Two cost records cover labour and extras.
        plan = Estimate(1, 90, 120, 500000, 60000, 15000, 1000)
        observed = Observed(1, 150, 60000, 20000, 30000, 300000, 20000)
        self.assertEqual(self.ledger.summary(ORDER)["received"], 0)
        for row in [(1, "payment", 300000, PAYMENT), (2, "fee", 30000, PAYMENT),
                    (3, "refund", 20000, PAYMENT), (4, "cost", 150000), (5, "cost", 20000)]:
            self.assertTrue(self.post(*row))
            self.assertFalse(self.post(*row))
        actual = self.ledger.summary(ORDER)
        self.assertEqual(actual, dict(price=500000, received=300000, refunded=20000,
                                      fee=30000, cost=170000, proceeds=280000, net=80000, events=5))
        self.assertEqual(actual["net"], compare(plan, observed)["observed"]["net"])

    def test_restart_duplicate_notification_and_conflicts(self):
        self.post(1, "payment", 500000, PAYMENT)
        with closing(sqlite3.connect(self.path)) as db:
            resumed = Ledger(db)
            self.assertFalse(resumed.register(ORDER, 500000, accepted=True))
            for event in (key(1), key(2), key(2)):
                self.assertFalse(resumed.record(ORDER, event, "payment", 500000,
                                                confirmed=True, payment=PAYMENT))
        for attempt in [(1, "cost", 1), (2, "fee", 1), (3, "payment", 400000, PAYMENT),
                        (2, "payment", 500000, key(4))]:
            with self.assertRaises(ValueError):
                self.post(*attempt)
        with self.assertRaises(ValueError):
            self.ledger.register(ORDER, 600000, accepted=True)
        self.assertEqual(self.ledger.summary(ORDER)["events"], 1)
        self.assertEqual(self.ledger.summary(ORDER)["net"], 500000)

    def test_payment_binding_and_refund_cap_are_per_receipt(self):
        self.ledger.register(OTHER, 500000, accepted=True)
        self.post(1, "payment", 100, PAYMENT)
        self.post(2, "payment", 400, key(22))
        for kind in ("payment", "refund", "fee"):
            with self.assertRaises(ValueError):
                self.ledger.record(OTHER, key(3), kind, 100, confirmed=True, payment=PAYMENT)
        with self.assertRaises(ValueError):
            self.ledger.record(OTHER, key(1), "cost", 100, confirmed=True)
        self.assertEqual(self.ledger.summary(OTHER)["events"], 0)
        self.post(4, "refund", 40, PAYMENT)
        with self.assertRaises(ValueError):
            self.post(5, "refund", 61, PAYMENT)
        self.post(5, "refund", 60, PAYMENT)
        self.post(6, "refund", 400, key(22))
        self.post(7, "cost", 3)
        self.assertEqual(self.ledger.summary(ORDER)["net"], -3)
        self.assertFalse(self.post(8, "payment", 100, PAYMENT))

    def test_only_accepted_and_confirmed_bounded_inputs(self):
        for flag in (False, 1, None, "accepted"):
            with self.assertRaises(ValueError):
                self.ledger.register(OTHER, 100, accepted=flag)
            with self.assertRaises(ValueError):
                self.ledger.record(ORDER, key(1), "payment", 100, confirmed=flag, payment=PAYMENT)
        with self.assertRaises(ValueError):
            self.ledger.record(OTHER, key(1), "cost", 10, confirmed=True)
        with self.assertRaises(ValueError):
            self.ledger.summary(OTHER)
        for bad in (True, 0, -1, "100", 2.5, 10**30):
            with self.assertRaises(ValueError):
                self.ledger.register(OTHER, bad, accepted=True)
            with self.assertRaises(ValueError):
                self.post(1, "cost", bad)
        for kind, payment in (("refund", PAYMENT), ("fee", PAYMENT), ("payment", None),
                              ("payment", "bad"), ("refund", None), ("cost", PAYMENT),
                              ("debit", None)):
            with self.assertRaises(ValueError):
                self.post(1, kind, 1, payment)
        for bad in (123, "a" * 63, "G" * 64, "a" * 64 + "\n"):
            with self.assertRaises(ValueError):
                self.ledger.record(ORDER, bad, "cost", 10, confirmed=True)
            with self.assertRaises(ValueError):
                self.ledger.register(bad, 1, accepted=True)
        self.assertEqual(self.ledger.summary(ORDER)["events"], 0)

    def test_cancel_before_and_after_staging_rolls_back_cleanly(self):
        for signals in ([True], [0], [None], [False, True]):
            with self.assertRaises(CancelledError):
                self.post(1, "payment", 100, PAYMENT, cancelled=iter(signals).__next__)
            self.assertFalse(self.db.in_transaction)
            self.assertEqual(self.ledger.summary(ORDER)["events"], 0)
        self.assertTrue(self.post(1, "payment", 100, PAYMENT))
        with self.assertRaises(CancelledError):
            self.ledger.register(OTHER, 5, accepted=True, cancelled=iter([False, True]).__next__)
        self.assertTrue(self.ledger.register(OTHER, 9, accepted=True))

    def test_concurrent_receipt_and_refunds(self):
        def send(n, kind, amount):
            with closing(sqlite3.connect(self.path)) as db:
                try:
                    return Ledger(db).record(ORDER, key(n), kind, amount,
                                             confirmed=True, payment=PAYMENT)
                except ValueError:
                    return "rejected"
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda n: send(n, "payment", 100), range(8)))
            self.assertCountEqual(results, [True] + [False] * 7)
            results = list(pool.map(lambda n: send(n, "refund", 60), (10, 11)))
            self.assertCountEqual(results, [True, "rejected"])
        self.assertEqual(self.ledger.summary(ORDER)["net"], 40)

    def test_reject_foreign_database_and_transaction_without_committing(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE unrelated(x)")
            with self.assertRaises(ValueError):
                Ledger(db)
            self.assertEqual(db.execute("SELECT name FROM sqlite_master").fetchall(), [("unrelated",)])
        self.db.execute("BEGIN")
        with self.assertRaises(ValueError):
            self.post(1, "cost", 1)
        self.assertTrue(self.db.in_transaction)
        self.db.rollback()
        self.db.isolation_level = None
        with self.assertRaises(ValueError):
            self.post(1, "cost", 1)
        if hasattr(sqlite3.Connection, "autocommit"):
            for mode in (True, False):
                with closing(sqlite3.connect(":memory:", autocommit=mode)) as db:
                    with self.assertRaises(ValueError):
                        Ledger(db)
