import tempfile
import unittest
from pathlib import Path

from skynet_runtime.store import Store
from skynet_runtime.learning import GAPS


class RepairHistory(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "db"
        self.open_store()
        self.key = "repair-order-margin"

    def open_store(self):
        self.db = Store(self.path)
        self.addCleanup(self.db.close)

    def step(self, day, dates):
        snapshot = dict(day=day, history=[], evidence={self.key:dates}, checks={"order-margin": not dates})
        gaps = {self.key: (*GAPS[self.key], dates)} if dates else {}
        return self.db.apply_learning(self.db.learning_snapshot(), snapshot, {}, gaps,
                                      repairs={self.key: GAPS[self.key]})

    def test_recovers_restarts_and_repeats(self):
        dates = ["2026-12-%02d" % d for d in range(10, 15)]
        self.step(dates[1], dates[:2])
        first = self.db.list_capability_proposals()[0]
        self.step(dates[2], [])
        self.assertFalse(self.step(dates[2], []))
        self.assertEqual(self.db.list_capability_proposals(), [])
        self.open_store()
        self.step(dates[3], dates[3:4])
        self.assertEqual(self.db.learning_snapshot()["actions"][self.key], "observe")
        self.step(dates[4], dates[3:])
        current, = self.db.list_capability_proposals()
        past, = self.db.list_capability_proposals("historical")
        self.assertEqual(first["id"], past["id"])
        self.assertNotEqual(current["id"], past["id"])

    def test_owner_decision_and_other_proposals_survive(self):
        self.step("2026-12-11", ["2026-12-10", "2026-12-11"])
        with self.db.db:
            self.db.db.execute("UPDATE capability_proposals SET status='rejected'")
        self.db.propose_capability("other", "manual", "review")
        self.step("2026-12-12", [])
        self.step("2026-12-14", ["2026-12-13", "2026-12-14"])
        self.assertEqual(self.db.learning_snapshot()["actions"][self.key], "decided")
        self.assertEqual(len(self.db.list_capability_proposals("rejected")), 1)
        self.assertEqual(len(self.db.list_capability_proposals()), 1)

    def test_new_single_failure_resets_backlog(self):
        self.step("2026-12-11", ["2026-12-10", "2026-12-11"])
        self.step("2026-12-12", ["2026-12-12"])
        self.assertFalse(self.db.list_capability_proposals())
        self.assertEqual(self.db.learning_snapshot()["actions"][self.key], "observe")

    def test_priority_tracks_current_episode_after_restart(self):
        from skynet_runtime import learning as learn
        from skynet_runtime.skill_review import condition
        from skynet_runtime.config import Settings
        from datetime import datetime, timezone
        from unittest.mock import patch
        with patch.dict("os.environ", {"TELEGRAM_ALLOWED_USER_IDS":"42",
                                      "TELEGRAM_BOT_TOKEN":"test"}, clear=True):
            settings = Settings.from_env()

        def tick(day, routing, margin):
            def exercise(key, seed):
                if key == "dialogue-routing" and routing:
                    return condition(routing, False)
                if key == "order-margin" and margin:
                    return condition("margin-net", False)
                return True
            with patch.object(learn, "exercise", exercise):
                learn.update(self.db, settings, datetime(2026,12,day,tzinfo=timezone.utc))

        tick(10, "file-name", True)
        tick(11, "file-name", True)
        tick(12, "path-boundary", True)
        self.open_store()
        self.assertIn(learn.SKILLS["order-margin"][0], learn.priority(self.db))
        tick(13, "path-boundary", False)
        self.assertIn(learn.SKILLS["dialogue-routing"][0], learn.priority(self.db))
        tick(15, "path-boundary", True)
        self.assertFalse(self.db.list_capability_proposals())
        tick(16, None, True)
        self.assertIn(learn.SKILLS["order-margin"][0], learn.priority(self.db))
        self.assertIn("в очереди 1 · в истории 3", learn.report(self.db, settings, 42))

    def test_summary_excludes_unrelated_proposals(self):
        from skynet_runtime import learning as learn
        from types import SimpleNamespace
        self.step("2026-12-11", ["2026-12-10", "2026-12-11"])
        self.db.propose_capability("other", "private", "private")
        self.db.propose_capability("repair-order-screen", "private", "private")
        settings = SimpleNamespace(telegram_allowed_user_ids={42})
        summary = learn.report(self.db, settings, 42)
        self.assertIn("в очереди 1 · в истории 0", summary)
        self.assertNotIn("private", summary)

    def test_decided_repair_is_not_a_new_assignment(self):
        from skynet_runtime.learning import priority
        self.step("2026-12-11", ["2026-12-10", "2026-12-11"])
        with self.db.db:
            self.db.db.execute("UPDATE capability_proposals SET status='rejected'")
        self.step("2026-12-12", ["2026-12-10", "2026-12-11", "2026-12-12"])
        self.assertIn("принято решение", priority(self.db))
