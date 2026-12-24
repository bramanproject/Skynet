from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilots.model_continuity import checkpoint, restore
from skynet_runtime import audit, mission, owner_plan, project_memory
from skynet_runtime.store import Store


class Continuity(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "local.sqlite"
        self.plan = dict(tasks=[dict(id=audit.ROOT, priority="direct", title="PrivateTitle",
                                     status="doing", source="chat", audit=audit.PLAN["version"])],
                         priorities={}, reviews=[])
        self.completed = dict(audit.EVIDENCE)
        with closing(Store(self.path)) as store:
            project_memory.handle(store, 29, "skynet решение Включить отчёт по продажам", 111)
            self.stamp = checkpoint(store, 29, self.plan, self.completed, limit=350)

    def request(self, **extra):
        options = dict(owner=29, plan=self.plan, completed=self.completed, limit=350,
                       expected=self.stamp, model="demo-b", profile="guarded")
        options.update(extra)
        with closing(Store(self.path)) as store:
            return restore(store, **options)

    def test_restart_keeps_identity_restrictions_goal_and_local_memory(self):
        first = self.request(model="demo-a", profile="private")
        with closing(Store(self.path)) as store:
            project_memory.handle(store, 29, "медиа решение Другой проект", 112)
            project_memory.handle(store, 30, "skynet решение Другой владелец", 113)
        second = self.request()
        self.assertNotEqual(first["model"], second["model"])
        self.assertEqual(first["messages"], second["messages"])
        self.assertEqual(second["max_tokens"], 350)
        self.assertNotIn("tools", second)
        self.assertIn(mission.MISSION, second["messages"][0]["content"])
        self.assertIn(mission.RULES, second["messages"][0]["content"])
        self.assertIn(audit.STEPS[5], second["messages"][1]["content"])
        self.assertIn(audit.stage_checks()[5], second["messages"][1]["content"])
        for private in ("отчёт по продажам", "Другой", "PrivateTitle", self.stamp):
            self.assertNotIn(private, str(second))
        with closing(Store(self.path)) as store:
            local = project_memory.digest(store, 29, "skynet")
            self.assertIn("Включить отчёт по продажам", local)
            self.assertNotIn("Другой", local)
            self.assertIsNone(store.next_job())

    def test_checkpoint_cannot_follow_changed_scope_policy_or_goal(self):
        for options in (dict(owner=30), dict(limit=351), dict(completed={}),
                        dict(plan=owner_plan._Plan(self.plan, "", True))):
            with self.assertRaises(ValueError):
                self.request(**options)
        with patch.object(mission, "RULES", "Changed"):
            with self.assertRaisesRegex(ValueError, "Stale"):
                self.request()
        self.plan["tasks"][0]["status"] = "blocked"
        with self.assertRaises(ValueError):
            self.request()

    def test_conflict_removal_and_pause(self):
        with closing(Store(self.path)) as store:
            project_memory.handle(store, 29, "skynet решение Отключить отчёт по продажам", 114)
            with self.assertRaisesRegex(ValueError, "decisions"):
                checkpoint(store, 29, self.plan, self.completed, limit=350)
            project_memory.handle(store, 29, "skynet убрать 111", 115)
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.request()
        with closing(Store(self.path)) as store:
            store.set_paused(True)
        with self.assertRaisesRegex(ValueError, "Paused"):
            self.request()

    def test_expired_decision_blocks_new_profile(self):
        with closing(Store(self.path)) as store:
            project_memory.handle(store, 29, "skynet решение Проверять отчёт до 2026-10-10", 117)
            with patch.object(store, "today", return_value="2026-10-10"):
                self.stamp = checkpoint(store, 29, self.plan, self.completed, limit=350)
        with patch.object(Store, "today", return_value="2026-10-11"):
            with self.assertRaisesRegex(ValueError, "decisions"):
                self.request()

    def test_unverified_predecessor_reopens_the_chain(self):
        evidence = {n: "demo" for n in range(1, 21)}
        self.assertIn(20, audit.consistent(evidence))
        for removed in (11, 15, 16, 17, 18, 19):
            trial = dict(evidence)
            del trial[removed]
            self.assertNotIn(20, audit.consistent(trial))
