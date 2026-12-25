"""No recipient or external action. Decisions belong to a single test fixture."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from pilots.offer_review import Draft, ReviewQueue

FIRST = Draft("Тестовая версия", "1" * 64, "a" * 64)
SECOND = replace(FIRST, text="Проверить повторы")


class DemoReview(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.sqlite"
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.q = ReviewQueue(self.db)
        self.card = "9" * 64

    def test_retry_and_recovery_do_not_duplicate_or_reset(self):
        old = self.q.stage(self.card, FIRST)
        self.assertEqual(self.q.stage(self.card, FIRST), old)
        self.assertEqual(self.q.pending(), (self.card,))
        self.q.simulate(self.card, old, FIRST, "accept")
        with closing(sqlite3.connect(self.path)) as db:
            again = ReviewQueue(db)
            self.assertEqual(again.pending(), ())
            self.assertEqual(again.stage(self.card, FIRST), old)
            self.assertEqual(again.status(self.card, old, FIRST), "test_accepted")
            again.simulate(self.card, old, FIRST, "accept")
            with self.assertRaises(ValueError):
                again.simulate(self.card, old, FIRST, "decline")
        self.assertNotIn(FIRST.text.encode(), self.path.read_bytes())

    def test_text_or_files_or_scope_change_requires_fresh_review_even_after_revert(self):
        for n, alternative in enumerate([SECOND, replace(FIRST, attachment="b" * 64),
                                         replace(FIRST, pin="2" * 64)], 1):
            card = str(n) * 64
            old = self.q.stage(card, FIRST)
            self.q.simulate(card, old, FIRST, "accept")
            with self.assertRaises(ValueError):
                self.q.status(card, old, alternative)
            new = self.q.stage(card, alternative, previous=old)
            self.assertEqual(self.q.status(card, new, alternative), "pending")
            restored = self.q.stage(card, FIRST, previous=new)
            self.assertNotEqual(restored, old)
            for stale in (new, old):
                with self.assertRaises(ValueError):
                    self.q.simulate(card, stale, FIRST, "accept")
            self.assertEqual(self.q.status(card, restored, FIRST), "pending")
        self.assertEqual(len(self.q.pending()), 3)

    def test_withdrawal_and_cross_card_replay(self):
        old = self.q.stage(self.card, FIRST)
        other = "a" * 64
        second = self.q.stage(other, FIRST)
        with self.assertRaises(ValueError):
            self.q.simulate(other, old, FIRST, "accept")
        self.q.simulate(self.card, old, FIRST, "accept")
        self.q.simulate(self.card, old, FIRST, "cancel")
        self.q.simulate(self.card, old, FIRST, "cancel")
        with self.assertRaises(ValueError):
            self.q.simulate(self.card, old, FIRST, "accept")
        self.q.simulate(other, second, FIRST, "decline")
        self.assertEqual(self.q.pending(), ())
        self.assertEqual(self.q.status(self.card, old, FIRST), "cancelled")
        self.assertEqual(self.q.status(other, second, FIRST), "test_declined")

    def test_one_winner_on_concurrent_edits(self):
        old = self.q.stage(self.card, FIRST)
        def worker(message):
            with closing(sqlite3.connect(self.path)) as conn:
                try:
                    return ReviewQueue(conn).stage(self.card, replace(FIRST, text=message), previous=old)
                except ValueError:
                    return None
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(worker, ("Один", "Два")))
        self.assertEqual(sum(bool(r) for r in results), 1)
        self.assertEqual(self.q.pending(), (self.card,))

    def test_fail_closed_without_a_valid_receipt(self):
        for bad in (replace(FIRST, text=""), replace(FIRST, attachment=""), replace(FIRST, pin=None)):
            with self.assertRaises(ValueError):
                self.q.stage(self.card, bad)
        old = self.q.stage(self.card, FIRST)
        for decision in (True, "send", "approve", None):
            with self.assertRaises(ValueError):
                self.q.simulate(self.card, old, FIRST, decision)
        with self.assertRaises(ValueError):
            self.q.stage(self.card, SECOND)
        with self.assertRaises(ValueError):
            self.q.stage("a" * 64, FIRST, previous=old)
        self.assertEqual(self.q.pending(), (self.card,))

    def test_invalid_unicode_cannot_share_a_decision_with_another_string(self):
        valid = replace(FIRST, text="Черновик \U0001f600")
        invalid = replace(valid, text="Черновик \ud83d\ude00")
        old = self.q.stage(self.card, valid)
        self.q.simulate(self.card, old, valid, "accept")
        with self.assertRaises(ValueError):
            self.q.status(self.card, old, invalid)
        with self.assertRaises(ValueError):
            self.q.stage(self.card, invalid, previous=old)

    def test_transaction_mode_must_allow_commit_and_rollback(self):
        options = [dict(isolation_level=None)]
        if hasattr(sqlite3.Connection, "autocommit"):
            options.extend([dict(autocommit=True), dict(autocommit=False)])
        for kwargs in options:
            with closing(sqlite3.connect(":memory:", **kwargs)) as db, self.assertRaises(ValueError):
                ReviewQueue(db)
