"""Public rehearsal. Private holdouts and reviewer credentials stay outside Git."""
from contextlib import closing
import json
import sqlite3
import tempfile
import unittest

from pilots import blind_critique as critique, review_exam as exam
from pilots.review_session import register_dispatch, dispatch_trial
from pilots.route_trial import Task
from test_review_recovery import ROSTER


class BlindCritique(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.file = directory.name + "/exam.sqlite"
        self.db = sqlite3.connect(self.file)
        self.addCleanup(self.db.close)
        self.route = ("a"*64, "b"*64, Task(2,800,200), Task(3,100,300),
                      ROSTER, {1:1,2:2,3:3}, 10)
        register_dispatch(self.db, *self.route)
        status, plan = dispatch_trial(self.db, *self.route)
        self.assertEqual(status, "issued")
        self.identity = {1:"critic", 2:"writer", 3:"backup"}
        self.items = {"secret1":"abc", "secret2":"abcd"}
        self.args = ("d"*40, "Exactly three characters", self.items, plan, self.identity)
        self.packet = critique.begin(self.db, *self.args)
        self.reply = dict(id=self.packet["id"], results={
            label: dict(verdict="pass" if len(value)==3 else "fail",
                        reason=f"Observed length {len(value)}", example=f"Count characters in {value}")
            for label, value in self.packet["artifacts"].items()
        })

    def test_blind_recovery_through_score(self):
        self.assertEqual(set(self.packet), {"id", "criterion", "artifacts"})
        for private in ("secret1", "secret2", "critic", "writer", self.args[0], "verdict"):
            self.assertNotIn(private, json.dumps(self.packet))
        run = (self.packet["id"], self.args[0])
        exam.begin(self.db, *run, {"secret1": True, "secret2": False})
        self.db.close()
        with closing(sqlite3.connect(self.file)) as db:
            self.assertEqual(critique.begin(db, *self.args), self.packet)
            for first in (True, False):
                result = critique.finish(db, *self.args, reviewer="critic", reply=self.reply)
                for key, verdict in result.items():
                    self.assertEqual(exam.record(db, *run, key, verdict, 2), first)
            self.assertEqual(exam.score(db, *run)["correct"], 2)
            self.assertEqual(exam.score(db, *run)["units"], 4)
            self.assertEqual(dispatch_trial(db, *self.route, receipt=(1,"accepted"))[0], "accepted")
            self.assertFalse(critique.stop(db, run[0]))
            with self.assertRaises(ValueError):
                critique.begin(db, *self.args)
            next(iter(self.reply["results"].values()))["reason"] = "Different observation"
            with self.assertRaises(ValueError):
                critique.finish(db, *self.args, reviewer="critic", reply=self.reply)

    def test_reject_stale_or_unassigned(self):
        with self.assertRaises(ValueError):
            critique.begin(self.db, *self.args[:-1], {1:"WRITER", 2:"writer"})
        for i, value in [(0,"c"*40), (1,"Different criterion"), (2,dict(self.items,secret1="xyz"))]:
            args = list(self.args)
            args[i] = value
            with self.assertRaises(ValueError):
                critique.finish(self.db, *args, reviewer="critic", reply=self.reply)
        with self.assertRaises(ValueError):
            critique.finish(self.db, *self.args, reviewer="writer", reply=self.reply)
        self.assertTrue(critique.stop(self.db, self.packet["id"]))
        with self.assertRaises(ValueError):
            critique.finish(self.db, *self.args, reviewer="critic", reply=self.reply)
        status, plan = dispatch_trial(self.db, *self.route, receipt=(1,"failed"))
        self.assertEqual((status, plan.reviewer), ("issued", 3))
        args = (*self.args[:3], plan, self.identity)
        other = critique.begin(self.db, *args)
        self.assertNotEqual(other["id"], self.packet["id"])
        with self.assertRaises(ValueError):
            critique.finish(self.db, *args, reviewer="backup", reply=self.reply)

    def test_no_evidence_or_partial_response(self):
        first = next(iter(self.reply["results"]))
        for field in ("example", "reason", "verdict"):
            msg = json.loads(json.dumps(self.reply))
            del msg["results"][first][field]
            with self.assertRaises(ValueError):
                critique.finish(self.db, *self.args, reviewer="critic", reply=msg)
        del self.reply["results"][first]
        with self.assertRaises(ValueError):
            critique.finish(self.db, *self.args, reviewer="critic", reply=self.reply)

    def test_mapping_drift_and_id_contract(self):
        with self.assertRaises(ValueError):
            critique.begin(self.db, *self.args[:2], {"bad id":"x", "Y":"y"}, *self.args[3:])
        critique.finish(self.db, *self.args, reviewer="critic", reply=self.reply)
        row = self.db.execute("SELECT mapping FROM critiques").fetchone()
        mapping = json.loads(row[0])
        left, right = mapping
        mapping[left], mapping[right] = mapping[right], mapping[left]
        with self.db:
            self.db.execute("UPDATE critiques SET mapping=?", (json.dumps(mapping),))
        with self.assertRaisesRegex(ValueError, "Damaged"):
            critique.finish(self.db, *self.args, reviewer="critic", reply=self.reply)

    def test_review_never_closes_a_callers_transaction(self):
        uid = self.packet["id"]
        self.db.execute("CREATE TABLE unrelated(note TEXT)")
        for operation in (
            lambda: critique.begin(self.db, *self.args),
            lambda: critique.stop(self.db, uid),
            lambda: critique.finish(self.db, *self.args, reviewer="critic", reply=self.reply),
        ):
            with self.subTest(operation=operation):
                self.db.execute("INSERT INTO unrelated VALUES ('pending')")
                with self.assertRaisesRegex(ValueError, "idle"):
                    operation()
                self.assertTrue(self.db.in_transaction)
                self.assertEqual(self.db.execute("SELECT COUNT(*) FROM unrelated").fetchone(), (1,))
                self.db.rollback()
                self.assertEqual(self.db.execute("SELECT COUNT(*) FROM unrelated").fetchone(), (0,))
        self.assertEqual(critique.begin(self.db, *self.args), self.packet)
        self.assertTrue(critique.stop(self.db, uid))
        self.db.close()
        with closing(sqlite3.connect(self.file)) as fresh:
            self.assertFalse(critique.stop(fresh, uid))
            with self.assertRaisesRegex(ValueError, "Cancelled"):
                critique.finish(fresh, *self.args, reviewer="critic", reply=self.reply)

    def test_disabled_implicit_transactions_fail_before_cancellation(self):
        self.db.isolation_level = None
        with self.assertRaisesRegex(ValueError, "idle"):
            critique.stop(self.db, self.packet["id"])
        self.db.isolation_level = ""
        self.assertEqual(critique.begin(self.db, *self.args), self.packet)

    def test_explicit_transaction_modes_fail_before_review(self):
        if not hasattr(sqlite3, "LEGACY_TRANSACTION_CONTROL"):
            return  # The autocommit keyword was introduced in Python 3.12.
        for mode in (False, True):
            with closing(sqlite3.connect(self.file, autocommit=mode)) as db:
                with self.assertRaisesRegex(ValueError, "idle"):
                    critique.stop(db, self.packet["id"])
        self.assertEqual(critique.begin(self.db, *self.args), self.packet)
