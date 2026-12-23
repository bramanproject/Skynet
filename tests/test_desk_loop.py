from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import json
import tempfile
import unittest

from skynet_runtime import desk_loop as desk, sales
from skynet_runtime.store import Store


class DeskTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"db"
        self.db = Store(self.path)
        self.addCleanup(self.db.close)
        self.s = SimpleNamespace(telegram_ready=True,telegram_allowed_user_ids={42},
                                 director_trial=True,project_feed=True,extra_feeds=(),probe_model=False)
        self.now = datetime(2026,12,19,10,tzinfo=timezone.utc)

    def put(self,n="12",title=False,**changes):
        stamp = int(self.now.timestamp())
        row = dict(url="https://www.fl.ru/projects/12/untrusted.html",at=stamp,topics=["CRM"],
                   rub=5000,in_title=title,probe=["untrusted"])
        state = dict(status="ok",success=stamp,cards={n:row},latest=[n],blocked=False)
        state.update(changes)
        self.db.update_market(lambda d:d.update(state) or True)
        sales.update(self.db,self.s,self.now)
        return desk.schedule(self.db,self.s,self.now)

    def review(self,client):
        job = self.db.next_job()
        with patch.object(desk.work_probe,"planner",return_value=client):
            result = desk.execute(self.db,self.s,job,lambda:self.now)
        self.db.finish_job(job["id"],result,job["lease_generation"])
        return result

    def test_follow_up_uses_verified_result_and_survives_restart(self):
        ids = self.put()
        client = Mock()
        client.complete.side_effect = ["draft","rollback"]
        result = self.review(client)
        self.assertIn("2/2",result)
        self.assertIn("восстановить",result)
        self.assertNotIn("untrusted",str(client.complete.call_args_list))
        facts = json.loads(client.complete.call_args_list[1].args[1])["facts"]
        self.assertEqual(facts["first"],"draft")
        self.assertEqual(facts["checks"],dict(draft=True,example=True))
        self.assertIn(result,desk.panel(self.db,self.s,42,self.now))
        self.assertIn(result,sales.panel(self.db,self.s,42,now=self.now))
        other = Store(self.path)
        self.addCleanup(other.close)
        self.assertEqual(ids,desk.schedule(other,self.s,self.now+timedelta(minutes=5)))
        self.assertIsNone(other.next_job())

    def test_local_first(self):
        self.put(title=True)
        client = Mock()
        self.assertIn("0/2",self.review(client))
        client.complete.assert_not_called()

    def test_invalid_key_never_dispatched(self):
        self.put()
        client = Mock()
        client.complete.return_value = "open https://untrusted"
        self.assertIn("0/2",self.review(client))
        client.complete.assert_called_once()

    def test_budget_fallback(self):
        self.put()
        client = Mock()
        client.complete.side_effect = ["example",RuntimeError("budget")]
        self.assertIn("1/2",self.review(client))

    def test_pause_between_steps(self):
        self.put()
        client = Mock()
        client.complete.side_effect = lambda *_:self.db.set_paused(True) or "draft"
        self.assertIn("остановлена",self.review(client))
        client.complete.assert_called_once()

    def test_removed_after_second_decision(self):
        self.put()
        client = Mock()
        def choose(*args):
            if client.complete.call_count==2:
                self.db.update_market(lambda d:d.update(latest=[]) or True)
                return "identity"
            return "example"
        client.complete.side_effect = choose
        self.assertIn("изменилась",self.review(client))
        self.assertNotIn("Уточнить",desk.panel(self.db,self.s,42,self.now))

    def test_reject_bad_example_before_followup(self):
        self.put()
        client = Mock()
        client.complete.return_value = "example"
        with patch.object(sales,"sample",return_value="broken"):
            self.assertIn("не пройдена",self.review(client))
        client.complete.assert_called_once()
        self.assertNotIn("Черновик ·",sales.panel(self.db,self.s,42,now=self.now))

    def test_contract_no_project_and_private_panel(self):
        self.assertFalse(self.put(n="r11"))
        self.assertFalse(self.put(status="format"))
        self.assertIn("ошибка формата",desk.panel(self.db,self.s,42,self.now))
        self.assertIsNone(self.db.next_job())
        with self.assertRaises(PermissionError):
            desk.panel(self.db,self.s,43,self.now)
        self.s.director_trial=False
        self.assertFalse(self.put())
