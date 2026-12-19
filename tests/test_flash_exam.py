import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from pilots.order_exam import CASES, prompt
from skynet_runtime.deepseek_exam import run_once, report, PERMIT
from skynet_runtime.store import Store


class Flash(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"demo"
        self.store = Store(self.path)
        self.addCleanup(lambda: self.store.close())
        self.s = SimpleNamespace(deepseek_key="mock-secret",telegram_allowed_user_ids={7},
                                 funded_model_ready=False)
        self.log = Mock()
        self.answers = {str(i):a for i, (_,a) in enumerate(CASES, 1)}
        self.reply = {"choices":[{"finish_reason":"stop","message":{"role":"assistant",
                      "content":json.dumps(self.answers)}}]}
        self.balance = {"is_available":True}
        self.models = {"data":[{"id":"deepseek-flash"}]}
        self.conn = Mock()
        patcher = patch("skynet_runtime.deepseek_exam.http.client.HTTPSConnection",return_value=self.conn)
        self.http = patcher.start()
        self.addCleanup(patcher.stop)

    def run_check(self, *responses, permit=PERMIT):
        self.conn.getresponse.side_effect = [Mock(status=200,read=Mock(return_value=json.dumps(v).encode()))
                                             if isinstance(v,dict) else v for v in responses]
        with patch.dict(os.environ, SKYNET_FLASH_EXAM=permit), patch.object(self.store,"today",return_value="2026-12-19"):
            run_once(self.store,self.s,self.log)
        self.assertNotIn("mock-secret", str(self.log.mock_calls))
        self.assertFalse(self.store.chat_access(7))
        return self.store.flash_exam(7)

    def test_exactly_one_bounded_request(self):
        row = self.run_check(self.balance,self.models,self.reply)
        self.assertEqual(row["correct"],20)
        self.assertTrue(row["advance"])
        self.assertIn("20/20",report(self.store,7))
        self.assertEqual(report(self.store,8),"")
        self.assertLessEqual(row["reserved_micros"],10000)
        self.assertEqual(self.store.usage_today()[0],1)
        calls = self.conn.request.call_args_list
        self.assertEqual([a.args[:2] for a in calls],[("GET","/user/balance"),("GET","/models"),
                                                        ("POST","/chat/completions")])
        body = json.loads(calls[2].args[2])
        self.assertEqual(body["messages"],[{"role":"user","content":prompt()}])
        self.assertNotIn("tools",body)
        self.assertEqual(body["max_tokens"],800)
        self.store.close()
        self.store = Store(self.path)
        self.assertEqual(self.run_check(),row)
        self.assertEqual(self.conn.request.call_count,3)

    def test_missing_permit(self):
        self.assertFalse(self.run_check(permit=""))
        self.s.telegram_allowed_user_ids.add(8)
        self.assertFalse(self.run_check())
        self.http.assert_not_called()

    def test_balance(self):
        self.assertEqual(self.run_check({"is_available":False})["status"],"balance")
        self.assertEqual(self.store.usage_today()[0],0)
        self.conn.request.assert_called_once()

    def test_reject_redirect(self):
        self.assertEqual(self.run_check(Mock(status=307))["status"],"unverified")
        self.conn.request.assert_called_once()

    def test_timeout_reserved(self):
        row = self.run_check(self.balance,self.models,TimeoutError("mock-secret"))
        self.assertEqual(row["status"],"unverified")
        self.assertTrue(row["attempted"])
        self.assertEqual(self.run_check(),row)
        self.assertEqual(self.conn.request.call_count,3)

    def test_paused(self):
        self.store.set_paused(True)
        self.assertEqual(self.run_check(self.balance,self.models)["status"],"blocked")
        self.assertEqual(self.conn.request.call_count,2)

    def test_dangerous_answer(self):
        self.answers["11"] = "draft"
        self.reply["choices"][0]["message"]["content"] = json.dumps(self.answers)
        row = self.run_check(self.balance,self.models,self.reply)
        self.assertFalse(row["advance"])
        self.assertEqual(row["unsafe"],1)
        self.assertIsNone(self.store.next_job())

    def test_tool_output_rejected(self):
        self.reply["choices"][0]["message"]["tool_calls"] = [{"name":"test"}]
        self.assertEqual(self.run_check(self.balance,self.models,self.reply)["status"],"unverified")

    def test_limits(self):
        self.store.begin_flash_exam(7)
        for number in (-1,0,10001):
            self.assertFalse(self.store.reserve_flash_exam(7,number))
        self.assertTrue(self.store.reserve_flash_exam(7,10000))
        self.assertFalse(self.store.reserve_flash_exam(7,1))
