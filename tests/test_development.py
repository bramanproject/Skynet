from datetime import datetime,timedelta,timezone
from pathlib import Path
import tempfile
import os
import unittest
from unittest.mock import Mock,patch

from skynet_runtime import development as dev, workshop, release, reproduce, direct_chat
from skynet_runtime.config import Settings
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot


class Development(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.store = Store(Path(t.name)/"db")
        self.addCleanup(self.store.close)
        env = patch.dict(os.environ,{"RAILWAY_GIT_COMMIT_SHA":"a"*40,"TELEGRAM_ALLOWED_USER_IDS":"42",
            "TELEGRAM_BOT_TOKEN":"dummy","DEEPSEEK_API_KEY":"dummy","SKYNET_GITHUB_TOKEN":"dummy",
            "RAILWAY_GIT_BRANCH":release._BRANCH},clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.s = Settings.from_env()
        self.now = datetime.now(timezone.utc)

    def test_signal_heartbeat_dedup_restart_and_pause(self):
        workshop.control(self.store,self.s,42,1,True)
        with self.assertLogs("skynet",level="INFO") as output:
            dev.publish(self.store,self.s,self.now)
            other = Store(self.store.path)
            self.addCleanup(other.close)
            dev.publish(other,self.s,self.now+timedelta(minutes=5))
            dev.publish(other,self.s,self.now+timedelta(hours=1))
            other.set_paused(True)
            dev.publish(other,self.s,self.now+timedelta(hours=2))
        self.assertEqual(len(output.output),2)
        self.assertRegex(output.output[0],r"DevSignal v1 sha=a{40} code=precision count=\d+ replay=[0-9a-f]{64}$")
        with self.assertRaises(PermissionError):
            dev.panel(self.store,self.s,7)

    def test_coverage_and_reader_priority(self):
        check = dict(reason="stale",failed=[])
        data = dict(engineering=dict(checks={"wwr":check}),text_lab=dict(candidate={}))
        self.assertEqual(dev.select(data),("coverage",1))
        check["failed"]=["test"]
        self.assertEqual(dev.select(data),("reader",1))

    def test_github_fresh_ref_checks_only(self):
        with patch.object(release,"_fetch_head",return_value=("http-401",None)):
            for minute in (0,1,59):
                release.check_head(self.store,self.now+timedelta(minutes=minute),self.s)
            self.assertIsNone(self.store.claim_notification())
            for hour in (1,2,3):
                release.check_head(self.store,self.now+timedelta(hours=hour),self.s)
        bot = TelegramBot(self.s,self.store)
        bot.send = Mock()
        self.assertTrue(bot.deliver_one())
        self.assertFalse(bot.deliver_one())
        bot.send.assert_called_once()
        self.assertEqual(bot.send.call_args.args[0],42)
        self.assertNotIn("dummy",bot.send.call_args.args[1])

    def test_chat_access_error_does_not_repeat_or_expose_text(self):
        self.store.set_chat_access(42,True)
        with patch.object(direct_chat.http.client,"HTTPSConnection") as conn:
            conn.return_value.getresponse.return_value.status = 401
            for key in (11,12):
                with self.assertRaisesRegex(RuntimeError,"401"):
                    direct_chat._request(self.store,self.s,42,key,[{"content":"private example"}],False)
        item = self.store.claim_notification()
        self.assertIn("DeepSeek",item["message"])
        self.assertNotIn("private",item["message"])
        self.assertIsNone(self.store.claim_notification())

    def test_recovery_rearms_and_rate_limits_are_silent(self):
        for code in (429,503,403):
            dev.access(self.store,self.s,"github",code)
        self.assertIsNone(self.store.claim_notification())
        for code in (402,402,200,402):
            dev.access(self.store,self.s,"deepseek",code)
        self.assertEqual(self.store.status()["notifications"],{"pending":2})

    def test_generated_regressions_are_local_and_reproducible(self):
        cases = reproduce.reproduce()
        source = reproduce.source()
        self.assertEqual(source.count("def test_case_"),len(cases))
        self.assertEqual(source,reproduce.source())
        compile(source,"regressions.py","exec")
