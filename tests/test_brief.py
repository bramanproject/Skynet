import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from skynet_runtime.agent import Agent
from skynet_runtime.brief import schedule_briefs, summary
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot


class BriefTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name)/"test.db")
        self.addCleanup(self.store.close)
        self.settings = SimpleNamespace(telegram_ready=True, telegram_allowed_user_ids={7,8},
                                        telegram_bot_token="dummy", funded_model_ready=False,
                                        fetch_allowed_hosts=set())
        self.now = datetime(2026,12,18,17,5,tzinfo=timezone.utc)

    def notice(self, hours=1):
        with patch.object(self.store,"now",return_value=(self.now-timedelta(hours=hours)).isoformat()):
            self.store.save_notice(7,"123","https://www.fl.ru/projects/123/private.html","unverified")

    def schedule(self):
        schedule_briefs(self.store,self.settings,self.now)

    def test_private_deduplicated_delivery_without_ai(self):
        self.notice()
        self.schedule()
        self.schedule()
        job = self.store.next_job()
        self.assertEqual(job["owner_telegram_user_id"],7)
        model = Mock()
        with patch("skynet_runtime.brief.datetime", wraps=datetime) as dt:
            dt.now.return_value = self.now
            result = Agent(model,self.store,self.settings).run_job(job)
        self.assertFalse(model.mock_calls)
        self.assertIn("пересланных заказов — 1", result)
        self.assertNotIn("private", result)
        self.store.finish_job(job["id"],result,job["lease_generation"],{7,8})
        self.schedule()
        self.assertIsNone(self.store.next_job())
        self.assertEqual(self.store.claim_notification()["recipient"],7)
        self.assertIsNone(self.store.claim_notification())

    def test_disabled_paused_and_window(self):
        self.schedule()
        self.notice()
        self.store.set_paused(True)
        self.schedule()
        self.store.set_paused(False)
        schedule_briefs(self.store,self.settings,self.now+timedelta(hours=1))
        self.store.set_brief(7,False)
        self.schedule()
        self.assertIsNone(self.store.next_job())
        self.assertFalse(summary(self.store,8,self.now))

    def test_opt_out_after_queuing(self):
        self.notice()
        self.schedule()
        job = self.store.next_job()
        self.store.set_brief(7,False)
        result = Agent(None,self.store,self.settings).run_job(job)
        self.assertEqual(result,"")
        self.store.finish_job(job["id"],result,job["lease_generation"],{7,8})
        self.assertIsNone(self.store.claim_notification())

    def test_owner_commands(self):
        bot = TelegramBot(self.settings,self.store)
        bot.send = Mock()
        for text, expected in [("/brief off","выключена"),("сводка","выключена"),("/brief on","включена")]:
            bot._handle({"message":{"message_id":1,"from":{"id":7},"chat":{"type":"private","id":7},"text":text}})
            self.assertIn(expected, bot.send.call_args.args[1])
            self.assertTrue(self.store.brief_enabled(8))

    def test_stale_and_skipped_ignored(self):
        self.notice(26)
        self.store.enqueue("source_collect",{})
        job = self.store.next_job()
        with patch.object(self.store,"now",return_value=(self.now-timedelta(hours=1)).isoformat()):
            self.store.finish_job(job["id"],"Сбор пропущен",job["lease_generation"])
        self.assertFalse(summary(self.store,7,self.now))
        self.schedule()
        self.assertIsNone(self.store.next_job())

    def test_progress_is_scoped_bounded_and_excludes_briefs(self):
        for i in range(6):
            self.store.enqueue("owner_prompt", {"telegram_user_id":7,"text":"secret"})
        self.store.enqueue("owner_prompt", {"telegram_user_id":8})
        self.store.enqueue("owner_brief", {"telegram_user_id":7})
        job = self.store.next_job()
        self.store.finish_job(job["id"], "private result", job["lease_generation"])
        self.store.next_job()
        self.assertEqual(self.store.owner_progress(7),
                         {"done":(1,[1]),"running":(1,[2]),"queued":(4,[6,5,4])})
        bot = TelegramBot(self.settings,self.store)
        bot.send = Mock()
        for phrase in ("Отчёт?", "прогресс", "/progress", "что в работе"):
            bot._handle({"message":{"message_id":1,"from":{"id":7},"chat":{"type":"private","id":7},"text":phrase}})
            body = bot.send.call_args.args[1]
            self.assertIn("Готово — 1",body)
            self.assertIn("В очереди — 4",body)
            self.assertNotIn("private",body)
            self.assertNotIn("secret",body)
        self.assertEqual(bot.send.call_count,4)
        self.assertEqual(self.store.owner_progress(9),{})
        with self.assertRaises(ValueError):
            self.store.owner_progress(True)
