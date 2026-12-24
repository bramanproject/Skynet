"""Automatic delivery tests with a fake provider and synthetic artifacts only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

from pilots import blind_critique
from pilots.review_dispatch import dispatch
from pilots.review_pair import ReviewPlan


def opinion(packet):
    return "critic", dict(id=packet["id"], results={
        label: dict(verdict="pass" if len(value) == 2 else "fail",
                    reason="Checked actual length", example="Measure " + value)
        for label, value in packet["artifacts"].items()})


class Delivery(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "dispatch.db"
        self.args = ("b"*40, "Two characters?", {"first": "xy", "second": "uvw"},
                     ReviewPlan(1, 2, 0, 0), {1: "writer", 2: "critic"})
        self.send = Mock(side_effect=opinion)

    def run_review(self, **options):
        with closing(sqlite3.connect(self.file)) as db:
            return dispatch(db, *self.args, send=self.send, **options)

    def test_blind_submission_terminal_replay_and_late_stop(self):
        received = self.run_review()
        self.assertEqual(received["status"], "reviewed")
        self.assertEqual(received["decisions"], {"first": True, "second": False})
        packet, = self.send.call_args.args
        self.assertEqual(set(packet), {"id", "criterion", "artifacts"})
        self.assertEqual(set(packet["artifacts"].values()), {"xy", "uvw"})
        for private in ("first", "second", "writer", "critic", self.args[0]):
            self.assertNotIn(private, json.dumps(packet))
        lookup = Mock()
        self.assertEqual(self.run_review(lookup=lookup), received)
        self.assertEqual(self.run_review(cancelled=True), received)
        lookup.assert_not_called()
        self.send.assert_called_once()
        self.assertNotIn(b"Checked actual length", self.file.read_bytes())

    def test_timeout_reconciles_after_restart_without_double_dispatch(self):
        self.send.side_effect = TimeoutError
        result = self.run_review()
        self.assertEqual(result["status"], "pending")
        self.assertEqual(result["recovery"], "lookup_only")
        self.assertEqual(self.run_review(), result)
        packet, = self.send.call_args.args
        lookup = Mock(side_effect=[None, ConnectionError(), opinion(packet)])
        self.assertEqual(self.run_review(lookup=lookup), result)
        self.assertEqual(self.run_review(lookup=lookup), result)
        accepted = self.run_review(lookup=lookup)
        self.assertEqual(accepted["status"], "reviewed")
        self.assertEqual(accepted["id"], result["id"])
        self.assertEqual(self.run_review(), accepted)
        self.send.assert_called_once()
        self.assertEqual(lookup.call_count, 3)
        self.assertTrue(all(c.args == (result["id"],) for c in lookup.call_args_list))

    def test_concurrent_and_reentrant_calls_have_one_sender(self):
        def submit(packet):
            self.assertEqual(self.run_review()["status"], "pending")
            return opinion(packet)
        self.send.side_effect = submit
        with ThreadPoolExecutor(max_workers=6) as workers:
            results = list(workers.map(lambda n: self.run_review(), range(16)))
        self.assertEqual(len(set(r["id"] for r in results)), 1)
        self.assertEqual(self.run_review()["status"], "reviewed")
        self.send.assert_called_once()

    def test_stopped_before_send_and_after_claim(self):
        stopped = self.run_review(cancelled=True)
        self.assertEqual(stopped["status"], "cancelled")
        self.assertEqual(self.run_review(), stopped)
        self.send.assert_not_called()
        self.args = ("c"*40, *self.args[1:])
        def submit(packet):
            self.run_review(cancelled=True)
            return opinion(packet)
        self.send.side_effect = submit
        self.assertEqual(self.run_review()["status"], "cancelled")
        lookup = Mock()
        self.assertEqual(self.run_review(lookup=lookup)["status"], "cancelled")
        self.send.assert_called_once()
        lookup.assert_not_called()

    def test_cancel_while_preflight_is_waiting_skips_provider(self):
        probes = []
        def revision():
            probes.append(1)
            if len(probes) == 2:
                self.run_review(cancelled=True)
            return self.args[0]
        result = self.run_review(current_sha=revision)
        self.assertEqual(result["status"], "cancelled")
        self.send.assert_not_called()

    def test_wrong_ticket_reviewer_or_missing_evidence_never_reissues(self):
        self.send.side_effect = lambda _: None
        result = self.run_review()
        packet, = self.send.call_args.args
        _, answer = opinion(packet)
        for wrong in (answer, ("writer", answer), ("critic", dict(answer, id="wrong")),
                      ("critic", dict(answer, results={}))):
            with self.assertRaises(ValueError):
                self.run_review(lookup=lambda uid: wrong)
            self.assertEqual(self.run_review(), result)
        self.assertEqual(self.run_review(lookup=lambda uid: opinion(packet))["status"], "reviewed")
        self.send.assert_called_once()

    def test_stale_revision_before_and_after_send(self):
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.run_review(current_sha=lambda: "e"*40)
        self.send.assert_not_called()
        current = [self.args[0]]
        def submit(packet):
            current[0] = "f"*40
            return opinion(packet)
        self.send.side_effect = submit
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.run_review(current_sha=lambda: current[0])
        self.assertEqual(self.run_review()["status"], "pending")
        self.send.assert_called_once()

    def test_failed_final_sha_probe_does_not_consume_the_only_send(self):
        revision = Mock(side_effect=[self.args[0], "e"*40])
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.run_review(current_sha=revision)
        self.send.assert_not_called()
        with closing(sqlite3.connect(self.file)) as db:
            uid, = db.execute("SELECT id FROM critiques").fetchone()
            self.assertIsNone(db.execute("SELECT id FROM review_sends").fetchone()[0])
        accepted = self.run_review(current_sha=lambda: self.args[0])
        self.assertEqual((accepted["id"], accepted["status"]), (uid, "reviewed"))
        self.assertEqual(self.run_review(), accepted)
        self.send.assert_called_once()

    def test_interrupt_before_receipt_cache_requires_lookup_only(self):
        finish = blind_critique.finish
        def interrupted(*args, **kwargs):
            finish(*args, **kwargs)
            raise RuntimeError("reply recorded, controller stopped")
        with patch.object(blind_critique, "finish", interrupted), self.assertRaises(RuntimeError):
            self.run_review()
        self.assertEqual(self.run_review()["status"], "pending")
        packet, = self.send.call_args.args
        self.assertEqual(self.run_review(lookup=lambda uid: opinion(packet))["status"], "reviewed")
        self.send.assert_called_once()

    def test_missing_claim_or_inconsistent_decisions_never_resend(self):
        self.run_review()
        for change in ("UPDATE review_sends SET decisions='{}'", "DELETE FROM review_sends"):
            with closing(sqlite3.connect(self.file)) as db, db:
                db.execute(change)
            with self.assertRaises(ValueError):
                self.run_review()
        self.send.assert_called_once()

    def test_reject_shared_and_unsafe_stores(self):
        with closing(sqlite3.connect(":memory:")) as db, self.assertRaises(ValueError):
            dispatch(db, *self.args, send=self.send)
        with closing(sqlite3.connect(self.file)) as db:
            db.execute("CREATE TABLE unrelated(value)")
            db.execute("INSERT INTO unrelated VALUES(1)")
            with self.assertRaisesRegex(ValueError, "idle"):
                dispatch(db, *self.args, send=self.send)
            self.assertTrue(db.in_transaction)
            db.rollback()
            with self.assertRaisesRegex(ValueError, "dedicated"):
                dispatch(db, *self.args, send=self.send)
        for bad in (dict(cancelled=1), dict(lookup=False), dict(current_sha="bad")):
            with self.assertRaises(ValueError):
                self.run_review(**bad)
        self.send.assert_not_called()
