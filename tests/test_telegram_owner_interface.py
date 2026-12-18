import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot


class TelegramOwnerInterfaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "telegram.sqlite3"))
        self.settings = SimpleNamespace(
            telegram_bot_token="test-token",
            telegram_allowed_user_ids=frozenset({12345}),
            telegram_ready=True,
        )
        self.bot = TelegramBot(self.settings, self.store)
        self.sent = []
        self.bot.send = lambda chat_id, text: self.sent.append((chat_id, text))

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def update(self, text="Привет, Skynet", user_id=12345, chat_id=12345, chat_type="private"):
        return {"message": {
            "message_id": 77,
            "text": text,
            "chat": {"id": chat_id, "type": chat_type},
            "from": {"id": user_id},
        }}

    def test_plain_language_message_is_queued_for_model(self):
        self.bot._handle(self.update())
        job = self.store.next_job()
        self.assertEqual(job["kind"], "owner_prompt")
        self.assertEqual(job["payload"]["text"], "Привет, Skynet")
        self.assertEqual(job["payload"]["telegram_user_id"], 12345)
        self.assertEqual(job["payload"]["telegram_chat_id"], 12345)
        self.assertEqual(job["payload"]["telegram_message_id"], 77)
        self.assertEqual(self.sent[0][0], 12345)

    def test_replayed_telegram_update_is_idempotent(self):
        update = self.update()
        self.bot._handle(update)
        self.bot._handle(update)
        first = self.store.next_job()
        self.assertEqual(first["kind"], "owner_prompt")
        self.assertEqual(first["lane"], "core")
        self.assertIsNone(self.store.next_job())
        count = self.store.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        self.assertEqual(count, 1)

    def test_tasks_and_cancel_commands_use_owner_scoped_store_methods(self):
        self.bot._handle(self.update(text="/run Сделай исследование"))
        queued = self.store.list_owner_jobs(12345)
        self.assertEqual(len(queued), 1)
        job_id = queued[0]["id"]
        self.bot._handle(self.update(text="/tasks"))
        self.assertIn(f"#{job_id}", self.sent[-1][1])
        self.bot._handle(self.update(text=f"/cancel {job_id}"))
        self.assertIn("отменена", self.sent[-1][1])
        self.assertEqual(self.store.list_owner_jobs(12345)[0]["status"], "cancelled")

    def test_company_report_read_only_and_aggregate(self):
        self.store.create_workstream("sales", "commercial", "Sales", "Pilot", "Find opportunities")
        self.store.enqueue("sales", {"secret": "private-payload"}, lane="revenue", workstream_id="sales")
        self.bot._handle(self.update(text="/company"))
        self.assertIn("commercial active: 1", self.sent[-1][1])
        self.assertIn("revenue queued: 1", self.sent[-1][1])
        self.assertNotIn("private-payload", self.sent[-1][1])
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)

    def test_finance_report_and_investment_read_only(self):
        self.bot._handle(self.update(text="/finance RUB"))
        self.assertIn("0.00 RUB", self.sent[-1][1])
        self.assertIn("не банковский баланс", self.sent[-1][1])
        self.bot._handle(self.update(text="/investments"))
        self.assertIn("Нет предложений", self.sent[-1][1])
        self.bot._handle(self.update(text="/finance XXX"))
        self.assertIn("Доступные валюты", self.sent[-1][1])
        self.bot._handle(self.update(text="/cancel -1"))
        self.assertIn("Укажи номер", self.sent[-1][1])
        self.assertIsNone(self.store.next_job())

    def test_company_reports_require_owner_private_chat(self):
        for cmd in ("/company", "/finance USD", "/investments"):
            self.bot._handle(self.update(text=cmd, user_id=999, chat_id=999))
        self.assertEqual(self.sent, [])

    def test_commercial_review_routes_to_revenue_lane(self):
        update = self.update(text="/opportunity https://example.org/request")
        self.bot._handle(update)
        self.bot._handle(update)
        job = self.store.next_job()
        self.assertEqual(job["kind"], "opportunity_review")
        self.assertEqual(job["lane"], "revenue")
        self.assertEqual(job["payload"]["url"], "https://example.org/request")
        self.assertIsNone(self.store.next_job())

    def test_commercial_review_rejects_insecure_url(self):
        self.bot._handle(self.update(text="/opportunity http://example.org/request"))
        self.assertIsNone(self.store.next_job())
        self.assertIn("HTTPS", self.sent[-1][1])

    def test_result_can_be_retrieved_after_delivery_failure(self):
        self.bot._handle(self.update(text="Привет"))
        job = self.store.next_job()
        self.store.finish_job(job["id"], "Сохранённый результат", job["lease_generation"])
        self.bot._handle(self.update(text=f"/result {job['id']}"))
        self.assertIn("Сохранённый результат", self.sent[-1][1])
        other_id = self.store.enqueue("owner_prompt", {"telegram_user_id": 999, "text": "secret"})
        self.bot._handle(self.update(text=f"/result {other_id}"))
        self.assertIn("не найдена", self.sent[-1][1])

    def test_non_allowlisted_user_is_ignored(self):
        self.bot._handle(self.update(user_id=999, chat_id=999))
        self.assertIsNone(self.store.next_job())
        self.assertEqual(self.sent, [])

    def test_group_chat_is_rejected_even_for_allowlisted_user(self):
        self.bot._handle(self.update(user_id=12345, chat_id=-100123, chat_type="supergroup"))
        self.assertIsNone(self.store.next_job())
        self.assertIn("личном чате", self.sent[0][1])

    def test_voice_is_not_misrepresented_as_supported(self):
        update = {"message": {
            "message_id": 78,
            "chat": {"id": 12345, "type": "private"},
            "from": {"id": 12345},
            "voice": {"file_id": "fake"},
        }}
        self.bot._handle(update)
        self.assertIn("пока не подключены", self.sent[0][1])
        self.assertIsNone(self.store.next_job())


if __name__ == "__main__":
    unittest.main()
