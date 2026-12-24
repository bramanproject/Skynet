import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from pilots.review_session import trial
from pilots.review_pair import ReviewPlan
from pilots.route_trial import Task
from test_review_recovery import FIRST, WRITER, BACKUP, ROSTER


class Sessions(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = folder.name + "/trials.sqlite"

    def run_trial(self, **kw):
        inputs = dict(key="a"*64, draft_hash="b"*64, draft=Task(2,800,200),
                      critique=Task(3,100,300), profiles=ROSTER,
                      families={1:1,2:2,3:3}, allowance=10)
        inputs.update(kw)
        db = sqlite3.connect(self.file)
        try:
            return trial(db, **inputs)
        finally:
            db.close()

    def test_changed_snapshot_rejected_before_replay(self):
        self.assertEqual(self.run_trial(), ReviewPlan(2,1,3,3))
        for change in (dict(draft_hash="c"*64), dict(draft=Task(2,799,200)),
                       dict(critique=Task(3,100,299)), dict(allowance=11),
                       dict(families={1:1,2:2,3:2}),
                       dict(profiles=(FIRST,WRITER,replace(BACKUP,available=False))),
                       dict(profiles=(FIRST,WRITER,replace(BACKUP,slot=4)), families={1:1,2:2,4:4})):
            with self.assertRaisesRegex(ValueError, "Changed"):
                self.run_trial(failure=1, **change)
        self.assertEqual(self.run_trial(profiles=ROSTER[::-1],failure=1), ReviewPlan(2,3,6,4))

    def test_concurrent_replay_and_exhaustion(self):
        self.run_trial()
        with ThreadPoolExecutor(4) as pool:
            answers = list(pool.map(lambda _: self.run_trial(failure=1), range(8)))
        self.assertEqual(answers, [ReviewPlan(2,3,6,4)]*8)
        self.assertIsNone(self.run_trial(failure=3))
        self.assertIsNone(self.run_trial(failure=1))
        self.assertIsNone(self.run_trial())

    def test_invalid_event_rolls_back_and_cancel_sticks(self):
        with self.assertRaises(ValueError):
            self.run_trial(failure=1)
        initial = self.run_trial()
        for failure in (True, 2, 3):
            with self.assertRaises(ValueError):
                self.run_trial(failure=failure)
            self.assertEqual(self.run_trial(), initial)
        self.assertIsNone(self.run_trial(cancel=True))
        self.assertIsNone(self.run_trial(failure=1))
        self.assertIsNone(self.run_trial())
        self.assertEqual(self.run_trial(key="d"*64), initial)

    def test_insufficient_balance_and_preemptive_cancel(self):
        self.run_trial(allowance=9)
        self.assertIsNone(self.run_trial(allowance=9, failure=1))
        self.assertIsNone(self.run_trial(allowance=9))
        self.assertIsNone(self.run_trial(key="e"*64, cancel=True))
        self.assertIsNone(self.run_trial(key="e"*64))
