"""Audit 20. Exercise the private prompt boundary without inference or billing."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from skynet_runtime import direct_chat, mission, owner_plan, project_memory
from skynet_runtime.model_turn import Turn
from skynet_runtime.store import Store


class ProviderContinuity(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "trial.db"
        self.plan = {"tasks": [
            dict(id="mission-20261221", source="chat", priority="direct", status="doing"),
            dict(id="private-example", source="site", priority="urgent",
                 status="planned", title="hidden-title", check="hidden-criterion"),
        ]}

    def capture(self, db, model):
        captured = []
        settings = SimpleNamespace(telegram_allowed_user_ids=(42,))
        job = dict(id=19, owner_telegram_user_id=42,
                   payload=dict(telegram_chat_id=42, telegram_user_id=42,
                                text="Сравни два варианта оформления."))

        def offline(store, config, owner, job_id, messages, native):
            captured.append(Turn.capture(messages, 1600, direct_chat.TOOLS if native else None))
            return {"finish_reason": "stop",
                    "message": {"role": "assistant", "content": "Сравнение завершено."}}

        with (patch.object(owner_plan, "current", return_value=self.plan),
              patch.object(direct_chat, "ready", return_value=True),
              patch.object(db, "chat_access", return_value=True),
              patch.object(db, "recent_owner_dialogue", return_value=[]),
              patch("skynet_runtime.release.runtime", return_value="offline"),
              patch("skynet_runtime.workshop.status", return_value="trial"),
              patch("skynet_runtime.source_audit.run", side_effect=AssertionError),
              patch.object(direct_chat, "_request", side_effect=offline),
              patch.object(db, "reserve_direct_chat") as reserve,
              patch("http.client.HTTPSConnection") as network):
            direct_chat.ask(db, settings, job)
            reserve.assert_not_called()
            network.assert_not_called()
        self.assertEqual(len(captured), 1)
        data = captured[0].request(model, profile="private" if model == "demo-a" else "guarded")
        for secret in ("Проверить макет отдельно", "hidden-title", "hidden-criterion",
                       "private-example"):
            self.assertNotIn(secret, str(data))
        return data

    def test_restart_switch_and_plan_refresh(self):
        first = Store(self.path)
        try:
            self.assertIn("Сохранено локально", project_memory.handle(
                first, 42, "skynet решение Проверить макет отдельно", 101))
            before = self.capture(first, "demo-a")
            system = before["messages"][0]["content"]
            self.assertIn(mission.MISSION, system)
            self.assertIn(mission.TOPICS["mission-20261221"], system)
            self.assertIn("Другие поручения без текста · 1", system)
            # Simulate a provider mutating its own copy.
            before["messages"][0]["content"] = "modified"
            before["tools"].clear()
        finally:
            first.close()

        second = Store(self.path)
        self.addCleanup(second.close)
        after = self.capture(second, "demo-b")
        self.assertEqual(after["messages"][0]["content"], system)
        self.assertEqual(after["max_tokens"], before["max_tokens"])
        self.assertTrue(after["tools"])
        self.assertNotEqual(before["model"], after["model"])
        rows = project_memory.records(second, 42, "skynet")
        self.assertEqual([(r["id"], r["kind"], r["text"]) for r in rows],
                         [(101, "решение", "Проверить макет отдельно")])
        self.assertEqual(project_memory.records(second, 43, "skynet"), [])
        self.assertEqual(project_memory.records(second, 42, "медиа"), [])

        self.plan["tasks"][0]["status"] = "done"
        updated = self.capture(second, "demo-b")["messages"][0]["content"]
        self.assertIn(mission.TOPICS["mission-20261221"] + " — выполнено", updated)
        self.assertNotIn(mission.TOPICS["mission-20261221"] + " — в работе", updated)
        self.assertIn(mission.MISSION, updated)
