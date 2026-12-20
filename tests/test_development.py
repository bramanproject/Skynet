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
        events = [x for x in output.output if "DevSignal v1" in x]
        reviews = [x for x in output.output if "MentorSignal v1" in x]
        self.assertEqual(len(events),2)
        self.assertEqual(len(reviews),2)
        self.assertRegex(reviews[0],r"MentorSignal v1 sha=a{40} reader=0 coverage=0 lab=0 precision=4$")
        self.assertRegex(events[0],r"DevSignal v1 sha=a{40} code=precision count=\d+ replay=[0-9a-f]{64}$")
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

    def test_worker_wakes_local_reviewer_once_on_commit_only(self):
        from threading import Event
        from skynet_runtime.main import _worker_loop
        for kind,fail,stale,expected in [
            ("project_rss",False,False,True), ("director_trial",True,False,True),
            ("deepseek_chat",False,False,True), ("owner_brief",False,False,False),
            ("desk_review",True,True,False), ("work_probe",False,True,False),
        ]:
            with self.subTest(kind=kind):
                stop,wake = Event(),Event()
                agent = Mock()
                def execute(job):
                    stop.set()
                    if stale:
                        self.store.finish_job(job["id"],"already settled",job["lease_generation"])
                    if fail:
                        raise ValueError("test failure")
                    return "private answer"
                agent.run_job.side_effect = execute
                self.store.enqueue(kind,{},lane="research")
                _worker_loop(1,self.store,agent,None,self.s,Mock(),stop,wake)
                self.assertEqual(wake.is_set(),expected)
                agent.run_job.assert_called_once()
                self.assertIsNone(self.store.next_job())

    def test_mentor_not_masked_by_unrelated_priority(self):
        data = {"engineering":{"checks":{"x":{"reason":"empty","failed":[],"escalated":True}}},
                "text_lab":{"cycle":{"approved":True,"scores":{"ru":{"before":{"false":2},"after":{"false":2}}}}}}
        self.assertEqual(dev.select(data),("coverage",1))
        self.assertEqual(dev.mentor_signal(data),dict(reader=0,coverage=1,lab=0,precision=2))
        data["text_lab"]["cycle"]["scores"]["ru"]["after"]["false"]=0
        self.assertEqual(dev.mentor_signal(data)["precision"],0)

    def test_mentor_change_and_resolution_even_without_new_primary_task(self):
        workshop.control(self.store,self.s,42,1,True)
        data = workshop.state(self.store,42)
        data["ideas"] = {"examined":0}
        check = {"reason":"stale","failed":[],"escalated":True}
        data["engineering"] = {"checks":{"wwr":check}}
        data["text_lab"] = {"candidate":{"false":0,"wrong":0,"missed":0}}
        with self.assertLogs("skynet",level="INFO") as log:
            for escalated in (True,True,False,False):
                check["escalated"] = escalated
                with self.store._db_lock,self.store.db:
                    workshop._save(self.store,42,data)
                dev.publish(self.store,self.s,self.now)
        notices = [x for x in log.output if "MentorSignal" in x]
        self.assertEqual(len(notices),2)
        self.assertIn("coverage=1",notices[0])
        self.assertIn("coverage=0",notices[1])
