from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

from pilots.order_holdout import CASES
from skynet_runtime import trial
from skynet_runtime.config import Settings
from skynet_runtime.store import Store


class DirectorTrialTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.until = (self.now+timedelta(days=29)).isoformat()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"db"
        self.db = Store(self.path)
        self.addCleanup(self.db.close)
        with patch.dict(os.environ,{"TELEGRAM_ALLOWED_USER_IDS":"42","TELEGRAM_BOT_TOKEN":"test",
                "DEEPSEEK_API_KEY":"fake","SKYNET_DIRECTOR_TRIAL":"1","SKYNET_PROBE_MODEL":"1",
                "SKYNET_PROBE_DAILY_USD":"50","SKYNET_PROBE_MONTHLY_USD":"50",
                "SKYNET_PROBE_CALLS_PER_DAY":"200","SKYNET_PROBE_UNTIL_UTC":self.until},clear=True):
            self.s = Settings.from_env()

    def test_trial_atomic_caps_and_fixed_end(self):
        def reserve(cost,kind="planning",until=self.until):
            return self.db.reserve_usage(cost,1000,100,100,trial=(until,kind))
        self.assertIsNotNone(reserve(10))
        self.assertIsNone(reserve(.000001))
        self.assertIsNotNone(reserve(15,"analysis"))
        self.assertIsNone(reserve(1,"analysis"))
        self.assertIsNone(reserve(1,"engineering",(self.now+timedelta(days=28)).isoformat()))
        self.assertIsNotNone(reserve(25,"engineering"))
        self.assertIsNone(reserve(.01,"engineering"))

        self.assertEqual(self.db.trial_reserved(),50_000_000)

    def test_private_before_trial_snapshot(self):
        self.db.trial_backup()
        path = self.path.parent/"backups"/"director-before-trial-v1.sqlite3"
        before = path.read_bytes()
        self.assertTrue(before)
        self.db.set_paused(True)
        self.db.trial_backup()
        self.assertEqual(path.read_bytes(),before)

    def test_expired_paused_or_disabled(self):
        self.assertFalse(trial.schedule(self.db,replace(self.s,director_trial=False),self.now))
        self.assertFalse(trial.schedule(self.db,self.s,self.now+timedelta(days=30)))
        self.db.set_paused(True)
        self.assertFalse(trial.schedule(self.db,self.s,self.now))
        self.assertIsNone(self.db.reserve_usage(1,100,50,50,trial=(self.until,"analysis")))

    def test_no_project_traffic_runs_local_diagnosis_without_inference(self):
        self.db.update_market(lambda s: s.update(status="unavailable") or True, "fl")
        settings = replace(self.s, project_feed=True, extra_feeds=("dev","contract"))
        planner = Mock()
        with patch("skynet_runtime.market.fetch_https") as fetch:
            result = trial.daily(self.db,settings,42,self.now,planner)
        self.assertIn("не удалось прочитать",result)
        self.assertIn("10/10",result)
        self.assertIn("Вакансии · Dev Remotely",result)
        planner.complete.assert_not_called()
        fetch.assert_not_called()
        self.assertIsNone(self.db.next_job())
        self.assertIsNone(self.db.claim_notification())

    def test_auto_run_blind_evaluation_and_engineering(self):
        ids = trial.schedule(self.db,self.s,self.now)
        self.assertEqual(len(ids),3)
        replies = [json.dumps([y for _,y in CASES]), '["ok","email","amount","duplicate","missing","duplicate"]']
        def respond(request,timeout):
            body = json.loads(request.data)
            self.assertNotIn("tools",body)
            if len(replies)==2:
                self.assertEqual(json.loads(body["messages"][1]["content"]),[x for x,_ in CASES])
            response = Mock()
            response.read.return_value = json.dumps({"choices":[{"message":{"content":replies.pop(0)}}],
                "usage":{"prompt_tokens":250,"completion_tokens":120}}).encode()
            return unittest.mock.MagicMock(__enter__=Mock(return_value=response))
        with patch("urllib.request.urlopen",side_effect=respond) as post:
            while (job:=self.db.next_job()):
                result = trial.execute(self.db,self.s,job,self.now)
                self.db.finish_job(job["id"],result,job["lease_generation"],[42])
            self.assertEqual(post.call_count,2)
        self.assertIn("30/30",trial.panel(self.db,self.s,42))
        self.assertIn("перестановок 6",trial.panel(self.db,self.s,42))
        self.assertIsNone(self.db.claim_notification())
        other = Store(self.path)
        self.addCleanup(other.close)
        self.assertEqual(trial.schedule(other,self.s,self.now),ids)
        self.assertIsNone(other.next_job())
        with self.assertRaises(PermissionError):
            trial.panel(other,self.s,43)

    def test_broken_reply(self):
        model = Mock()
        model.complete.return_value = '["draft"]'
        with self.assertRaises(ValueError):
            trial.blind(model)
