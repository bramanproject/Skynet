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


class LostAcknowledgement(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = folder.name + "/ack.db"

        self.call(register=True)

    def call(self, register=False, **kw):
        from pilots.review_session import dispatch_trial, register_dispatch
        db = sqlite3.connect(self.file)
        try:
            action = register_dispatch if register else dispatch_trial
            return action(db, "d"*64, "a"*64, Task(2,800,200), Task(3,100,300),
                                  ROSTER, {1:1,2:2,3:3}, 10, **kw)
        finally:
            db.close()

    def test_missing_ack_after_restart_is_not_failure(self):
        self.call()  # lost reply
        self.assertEqual(self.call(), ("pending", ReviewPlan(2,1,3,3)))
        self.assertEqual(self.call(receipt=(1,"accepted"))[0], "accepted")
        with self.assertRaises(ValueError):
            self.call(receipt=(1,"failed"))
        self.assertEqual(self.call()[0], "accepted")

    def test_racing_retries_issue_only_once(self):
        with ThreadPoolExecutor(6) as pool:
            for receipt, reviewer in [(None, 1), ((1, "failed"), 3)]:
                results = list(pool.map(lambda _: self.call(receipt=receipt), range(12)))
                self.assertEqual(sum(status == "issued" for status, _ in results), 1)
                self.assertEqual({plan.reviewer for _, plan in results}, {reviewer})
        self.assertEqual(self.call(receipt=(3,"failed")), ("exhausted", None))

    def test_late_receipts(self):
        self.call()
        with self.assertRaises(ValueError):
            self.call(receipt=(3,"accepted"))
        self.assertEqual(self.call(cancel=True), ("cancelled", None))
        self.assertEqual(self.call(receipt=(1,"failed")), ("cancelled", None))

    def test_missing_journal_does_not_issue_again(self):
        self.assertEqual(self.call()[0], "issued")
        self.call(receipt=(1, "accepted"))
        with sqlite3.connect(self.file) as db:
            db.execute("DELETE FROM dispatch_sessions")
            db.commit()
            with self.assertRaises(ValueError):
                self.call()
            db.execute("DROP TABLE dispatch_sessions")
        with self.assertRaises(sqlite3.OperationalError):
            self.call()
        with sqlite3.connect(self.file) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0], 0)

    def test_out_of_order_and_registration_replay(self):
        with self.assertRaises(ValueError):
            self.call(receipt=(1, "accepted"))
        self.assertEqual(self.call()[0], "issued")
        self.call(register=True)
        self.assertEqual(self.call()[0], "pending")
        self.assertEqual(self.call(receipt=(1, "failed")), ("issued", ReviewPlan(2,3,6,4)))
        self.assertEqual(self.call(receipt=(1, "failed"))[0], "pending")
        with self.assertRaises(ValueError):
            self.call(receipt=(1, "accepted"))
        self.call(receipt=(3, "accepted"))
        self.assertEqual(self.call(cancel=True)[0], "accepted")

    def test_cancel_before_issue_and_invalid_journal(self):
        self.assertEqual(self.call(cancel=True), ("cancelled", None))
        self.call(register=True)
        self.assertEqual(self.call(), ("cancelled", None))
        with sqlite3.connect(self.file) as db:
            for state, slot in (("pending", 3), ("exhausted", None), ("bogus", None)):
                db.execute("UPDATE dispatch_sessions SET state=?,slot=?", (state, slot))
                db.commit()
                with self.assertRaises(ValueError):
                    self.call()

    def test_interrupted_failover_is_atomic(self):
        self.call()
        with sqlite3.connect(self.file) as db:
            db.execute("""CREATE TRIGGER interrupt BEFORE UPDATE ON dispatch_sessions
                          BEGIN SELECT RAISE(ABORT,'interrupted'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                self.call(receipt=(1, "failed"))
            db.execute("DROP TRIGGER interrupt")
        self.assertEqual(self.call(), ("pending", ReviewPlan(2,1,3,3)))
        self.assertEqual(self.call(receipt=(1, "failed")), ("issued", ReviewPlan(2,3,6,4)))
