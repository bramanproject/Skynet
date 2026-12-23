import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from pilots.order_exam import CASES
from pilots.gpt_check import MODEL
from skynet_runtime.agent import Agent
from skynet_runtime.config import Settings
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot


class PanelExam(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name)/"app.db")
        self.addCleanup(self.store.close)
        env = patch.dict(os.environ, dict(TELEGRAM_ALLOWED_USER_IDS="42", TELEGRAM_BOT_TOKEN="fake",
            SKYNET_CLOUD_PILOT="approved-order-exam", SKYNET_PROVIDER_CAP_VERIFIED="1",
            CLOUD_PILOT_KEY="dummy-private"), clear=True)
        env.start()
        self.addCleanup(env.stop)
        settings = Settings.from_env()
        self.agent = Agent(None,self.store,settings)
        self.bot = TelegramBot(settings,self.store)
        self.bot.send = Mock()
        mock = patch("pilots.gpt_check.http.client.HTTPSConnection")
        self.http = mock.start()
        self.addCleanup(mock.stop)

    def send(self, text, uid=42, **extra):
        self.bot._handle({"message":dict(message_id=2, text=text, chat=dict(type="private",id=uid),
                                        **{"from":{"id":uid}}, **extra)})

    def test_status_off_untrusted_no_spend(self):
        self.send("/gpt")
        self.send("/gpt test",uid=43)
        self.send("/gpt test",forward_origin={})
        self.send("/gpt test extra")
        with patch.dict(os.environ, SKYNET_PROVIDER_CAP_VERIFIED="0"):
            self.send("/gpt test")
        self.assertIn("выключен", self.bot.send.call_args.args[1])
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()

    def test_recheck_before_dispatch(self):
        self.send("/gpt test")
        del os.environ["CLOUD_PILOT_KEY"]
        with self.assertRaises(RuntimeError):
            self.agent.run_job(self.store.next_job())
        self.http.assert_not_called()

    def test_delivery_and_duplicate_suppression(self):
        response = self.http.return_value.getresponse.return_value
        response.status = 200
        answers = {str(i):v for i,(_,v) in enumerate(CASES,1)}
        response.read.return_value = json.dumps(dict(model=MODEL,
            usage=dict(prompt_tokens=1000,completion_tokens=200),
            choices=[dict(finish_reason="stop",message=dict(role="assistant",content=json.dumps(answers)))])).encode()
        self.send("/gpt test")
        self.send("/gpt test")
        job = self.store.next_job()
        result = self.agent.run_job(job)
        self.assertNotIn("dummy-private",result)
        self.store.finish_job(job["id"],result,job["lease_generation"],{42})
        self.bot.deliver_one()
        self.assertIn("20/20",self.bot.send.call_args.args[1])
        self.send("/gpt test")
        self.assertIn("/result",self.bot.send.call_args.args[1])
        self.assertIsNone(self.store.next_job())
        self.http.return_value.request.assert_called_once()
        self.assertFalse(self.store.chat_access(42))

    def test_manual_exam_offline_and_private(self):
        self.send("/exam",uid=17)
        self.bot.send.assert_not_called()
        self.send("/exam")
        self.assertEqual(self.bot.send.call_count,2)
        self.assertIn("20.", self.bot.send.call_args.args[1])
        self.send(json.dumps({str(i):v for i,(_,v) in enumerate(CASES,1)}))
        self.assertIn("20/20",self.bot.send.call_args.args[1])
        self.send('/score {"1":"draft"}')
        self.assertIn("Нужен",self.bot.send.call_args.args[1])
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()

    def test_comparison_namespaced_no_inference(self):
        body = json.dumps({str(i):v for i,(_,v) in enumerate(CASES,1)})
        self.send("/models gpt "+body,uid=17)
        self.send("/models haiku "+body,forward_origin={})
        self.send("/models bad "+body)
        self.assertFalse(self.store.exam_answers(42))
        for name in ("gpt", "gemini"):
            self.send("/models "+name+" "+body)
        self.assertIn("Совместно",self.bot.send.call_args.args[1])
        self.assertEqual(set(self.store.exam_answers(42)), {"gemini","gpt"})
        self.assertFalse(self.store.exam_answers(420))
        self.send('/models gpt {"1":"draft"}')
        self.assertEqual(len(self.store.exam_answers(42)["gpt"]),20)
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()

    def test_private_check(self):
        self.send("/check CSV, отклик стоит 300 рублей")
        self.assertIn("плата", self.bot.send.call_args.args[1])
        self.send("/check Проверить Excel, отклик бесплатный")
        self.assertIn("черновик", self.bot.send.call_args.args[1])
        self.send("/check API пароль: NEVER_PRINT")
        self.assertNotIn("NEVER_PRINT",self.bot.send.call_args.args[1])
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()
