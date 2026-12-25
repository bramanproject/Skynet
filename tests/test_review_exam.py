"""Public examples only. Never import the examiner's actual holdout."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import sqlite3
import tempfile
import unittest

from pilots.review_exam import begin, cancel, record, score


class ReviewExam(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.file = directory.name + "/exam.db"
        self.run_id = ("demo", "a"*40)
        self.key = dict(A=True, B=False, C=False, D=True, E=True)
        with closing(sqlite3.connect(self.file)) as db:
            begin(db, *self.run_id, self.key)

    def test_aggregate_includes_failures_and_unavailable_after_restart(self):
        with closing(sqlite3.connect(self.file)) as db:
            for item, verdict in zip("ABCD", (True, False, True, False)):
                self.assertTrue(record(db, *self.run_id, item, verdict, 2))
            with self.assertRaisesRegex(ValueError, "incomplete"):
                score(db, *self.run_id)
        with closing(sqlite3.connect(self.file)) as db:
            begin(db, *self.run_id, dict(reversed(self.key.items())))
            record(db, *self.run_id, "E", None, 5)
            self.assertFalse(record(db, *self.run_id, "E", None, 5))
            self.assertEqual(score(db, *self.run_id), dict(
                total=5, correct=2, misses=1, false_rejections=1,
                unavailable=1, units=13, units_per_success=6.5))

    def test_no_success_no_fictitious_price_and_immutable_scores(self):
        with closing(sqlite3.connect(self.file)) as db:
            for item, expected in self.key.items():
                record(db, *self.run_id, item, not expected, 1)
            report = score(db, *self.run_id)
            self.assertIsNone(report["units_per_success"])
            self.assertEqual(report["units"], 5)
            for verdict, units in ((True, 1), (False, 2), (None, 1), (0, 1),
                                   (False, True), (False, 0), (False, -1)):
                with self.assertRaises(ValueError):
                    record(db, *self.run_id, "A", verdict, units)
            self.assertEqual(report, score(db, *self.run_id))

    def test_key_binding_and_cancellation(self):
        with closing(sqlite3.connect(self.file)) as db:
            for labels in ({}, {"A": 1}, {**self.key, "A": False}):
                with self.assertRaises(ValueError):
                    begin(db, *self.run_id, labels)
            with self.assertRaises(ValueError):
                begin(db, "demo", "b"*40, self.key)
            with self.assertRaises(ValueError):
                record(db, "demo", "b"*40, "A", True, 1)
            with self.assertRaises(ValueError):
                record(db, *self.run_id, "X", True, 1)
            self.assertFalse(cancel(db, "demo", "b"*40))
            self.assertTrue(cancel(db, *self.run_id))
        with closing(sqlite3.connect(self.file)) as db:
            self.assertFalse(cancel(db, *self.run_id))
            with self.assertRaises(ValueError):
                begin(db, *self.run_id, self.key)
            with self.assertRaises(ValueError):
                record(db, *self.run_id, "A", True, 1)
            with self.assertRaises(ValueError):
                score(db, *self.run_id)

    def test_concurrent_replay(self):
        def submit(item):
            with closing(sqlite3.connect(self.file)) as db:
                return record(db, *self.run_id, item, self.key[item], 3)
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(submit, "ABCDE"*4)), 5)
        with closing(sqlite3.connect(self.file)) as db:
            self.assertEqual(score(db, *self.run_id)["units"], 15)

    def test_free_success_and_late_cancel(self):
        with closing(sqlite3.connect(self.file)) as db:
            for item, wanted in self.key.items():
                record(db, *self.run_id, item, wanted, 0)
            self.assertFalse(cancel(db, *self.run_id))
            self.assertEqual(score(db, *self.run_id)["units_per_success"], 0)
