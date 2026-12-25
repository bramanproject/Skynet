import inspect
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from pilots import planner_review as review
from skynet_runtime import goal_planner


HEAD = inspect.getsource(goal_planner)
OLD = HEAD.replace("type(parents) is not tuple and type(parents) is not list", "iter(parents) is parents")
PAIR = (("a"*40, OLD), ("b"*40, HEAD))


class BlindReview(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = folder.name + "/review.db"
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)

    def start(self, **kwargs):
        return review.begin(self.db, PAIR, author="writer", reviewer="reader", **kwargs)

    def reply(self, packet):
        result = {"id": packet["id"]}
        for k in ("A", "B"):
            if "iter(parents)" in packet[k]:
                result[k] = dict(verdict="fail", reason="iterator inside wrapper",
                                 example="one shared iterator loses the pending source on retry")
            else:
                result[k] = dict(verdict="pass", reason="exact type check",
                                 example="same wrapper rejected twice before reading")
        return result

    def finish(self, reply, pair=PAIR, reviewer="reader"):
        return review.finish(self.db, pair, reviewer=reviewer, reply=reply)

    def test_preserve_unrelated_transaction_in_all_review_paths(self):
        packet = self.start()
        reply = self.reply(packet)
        self.db.execute("CREATE TABLE unrelated(n)")
        for action in (self.start,
                       lambda: review.stop(self.db, packet["id"], cancelled=True),
                       lambda: self.finish(reply)):
            with self.subTest(action=action):
                self.db.execute("INSERT INTO unrelated VALUES(1)")
                with self.assertRaisesRegex(ValueError, "idle"):
                    action()
                self.assertTrue(self.db.in_transaction)
                self.assertEqual(self.db.execute("SELECT n FROM unrelated").fetchall(), [(1,)])
                self.db.rollback()
                self.assertEqual(self.db.execute("SELECT n FROM unrelated").fetchall(), [])
        self.assertEqual(self.start(), packet)
        self.assertTrue(review.stop(self.db, packet["id"], cancelled=True))
        with sqlite3.connect(self.path) as fresh:
            self.addCleanup(fresh.close)
            self.assertFalse(review.stop(fresh, packet["id"]))
            with self.assertRaisesRegex(ValueError, "closed"):
                review.finish(fresh, PAIR, reviewer="reader", reply=reply)

    def test_no_implicit_commits_without_transaction_control(self):
        self.db.isolation_level = None
        with self.assertRaisesRegex(ValueError, "idle"):
            self.start()
        self.assertEqual(self.db.execute("SELECT name FROM sqlite_master").fetchall(), [])

    def test_double_delivery_reopen_and_no_source_in_receipt(self):
        with patch.object(review.secrets, "randbelow", return_value=1):
            packet = self.start()
        self.assertEqual(set(packet), {"id", "criterion", "A", "B"})
        self.assertNotIn("a"*40, str(packet))
        self.assertEqual(self.start(), packet)
        result = self.reply(packet)
        self.db.close()
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.assertEqual(self.finish(result), "corroborated")
        self.assertEqual(self.finish(result), "duplicate")
        with self.assertRaisesRegex(ValueError, "terminal"):
            self.start()
        self.assertFalse(review.stop(self.db, packet["id"]))
        self.assertNotIn("wrapper", str(self.db.execute("SELECT * FROM planner_reviews").fetchall()))
        result["B"]["reason"] = "conflicting delivery"
        with self.assertRaises(ValueError):
            self.finish(result)

    def test_stale_or_changed_evidence(self):
        result = self.reply(self.start())
        for change in (("c"*40, HEAD), ("b"*40, HEAD+"\n"), ("short", HEAD)):
            with self.assertRaises(ValueError):
                self.finish(result, (PAIR[0], change))
        with patch.object(review, "CRITERION", "new policy"):
            with self.assertRaises(ValueError):
                self.finish(result)
        self.assertEqual(self.finish(result), "corroborated")
        with self.assertRaises(ValueError):
            self.finish(result, (PAIR[0], ("c"*40, HEAD)))

    def test_cancel_timeout_and_reassignment(self):
        for cancelled in (False, True):
            packet = self.start()
            with self.assertRaises(ValueError):
                review.begin(self.db, PAIR, author="writer", reviewer="other")
            self.assertTrue(review.stop(self.db, packet["id"], cancelled=cancelled))
            if cancelled:
                with self.assertRaisesRegex(ValueError, "cancelled"):
                    self.start()
            else:
                self.assertNotEqual(self.start()["id"], packet["id"])
            with self.assertRaises(ValueError):
                self.finish(self.reply(packet))

    def test_incomplete_self_and_inverted_review(self):
        with self.assertRaises(ValueError):
            review.begin(self.db, PAIR, author="Writer", reviewer="writer")
        with self.assertRaises(ValueError):
            review.begin(self.db, list(PAIR), author="writer", reviewer="reader")
        with patch.object(review.secrets, "randbelow", return_value=0):
            result = self.reply(self.start())
        with self.assertRaises(ValueError):
            self.finish(result, reviewer="someone")
        for invalid in (None, {}, dict(result["A"], reason="?"), dict(result["A"], example="")):
            with self.assertRaises(ValueError):
                self.finish(dict(result, A=invalid))
        opposite = dict(result, A=result["B"], B=result["A"])
        self.assertEqual(self.finish(opposite), "disagreement")

    def test_static_check_rejects_silent_loss_and_missing_raise(self):
        self.assertTrue(review.guarded(HEAD))
        self.assertFalse(review.guarded(OLD))
        self.assertFalse(review.guarded(HEAD.replace("tuple(parents)", "()")))
        self.assertFalse(review.guarded(HEAD.replace("raise ValueError", "ValueError")))
        self.assertFalse(review.guarded("raise RuntimeError()"))
