import os
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from pilots.browser_desk import inspect_invoices, driver
from skynet_runtime.telegram import TelegramBot
from skynet_runtime.invoice_worker import HEADER,RU,HELP,process,run_queue,exercise


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.body = "350\n"+RU+"\nA1;шт;3;120;350"
        self.data = ((HEADER+"\nA1;kg;3;120;350").encode(),"350")

    def test_details_without_disclosure(self):
        report = process(self.body)
        self.assertIn("суммам сходится",report)
        self.assertIn("произведение — 1",report)
        for token in ("A1","120","350","шт"):
            self.assertNotIn(token,report)
        self.assertIn("не сходится",process(self.body.replace("350\n","360\n")))
        self.assertIn("не проверен",process(self.body[:-3]+"=2+2"))

    def test_private_input_bounds(self):
        for text in [self.body.replace("A1","test@example.test"),self.body.replace("A1","=exec"),
                     self.body.replace("350\n","NaN\n"),self.body+"\nA;g;1;9",
                     self.body+"\nA;g;1;9;9"*50,self.body+" "*10+"x"*4100]:
            self.assertEqual(process(text),HELP)
        report = process("50\n"+HEADER+"\nA;g;1;1;1"*50)
        self.assertIn("повтор",report)
        self.assertLess(len(report),4000)

    def test_private_route_before_model(self):
        store = Mock()
        bot = TelegramBot(SimpleNamespace(telegram_bot_token="unused",telegram_allowed_user_ids={42}),store)
        bot.send = Mock()
        store.reset_mock()
        def send(text,user=42,kind="private"):
            bot.send.reset_mock()
            bot._handle({"message":{"text":text,"message_id":7,"from":{"id":user},"chat":{"id":user,"type":kind}}})
            return bot.send.call_args.args[1] if bot.send.called else None
        for command in ("/invoice ","/Invoice\n","/invoice@Skynet "):
            self.assertEqual(send(command+self.body),process(self.body))
        self.assertEqual(send(self.body),HELP)
        self.assertIsNone(send("/invoice "+self.body,77))
        self.assertIsNone(send("/invoice "+self.body,42,"group"))
        self.assertFalse(store.mock_calls)

    def test_timeout_after_commit_and_conflict(self):
        saved = {}
        def commit(key,data):
            saved[key]=data
            raise TimeoutError()
        save = Mock(side_effect=commit)
        def run():
            return run_queue(["case1"],lambda k:self.data,save,saved.get)
        self.assertEqual(run()["checked"],1)
        self.assertEqual(run()["existing"],1)
        saved["case1"]="changed"
        self.assertEqual(run()["failed"],1)
        self.assertEqual(save.call_count,1)
        self.assertEqual(saved["case1"],"changed")

    def test_missing_receipt_and_malformed_queue(self):
        save = Mock()
        self.assertEqual(run_queue(["case1"],lambda k:self.data,save,lambda k:"")["failed"],1)
        save.assert_called_once()
        read = Mock()
        for ids in (["case1","case1"],["case2","../file"],["case1"]*11):
            with self.assertRaises(ValueError):
                run_queue(ids,read,save,read)
        read.assert_not_called()

    def test_local_replay(self):
        with patch("socket.socket",side_effect=AssertionError):
            for seed in range(41):
                self.assertTrue(exercise(seed))

    @unittest.skipUnless(driver() or os.getenv("RUNNER_OS")=="Linux","ChromeDriver unavailable")
    def test_full_chrome_queue(self):
        first,second = inspect_invoices()
        self.assertEqual(first,dict(checked=3,invalid=1,failed=0,existing=0))
        self.assertEqual(second,dict(checked=0,invalid=1,failed=0,existing=3))
