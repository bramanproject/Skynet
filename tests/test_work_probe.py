from dataclasses import replace
from datetime import datetime, timezone, timedelta
from email.utils import format_datetime
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from skynet_runtime import market, sales, work_probe as probe
from skynet_runtime.config import Settings
from skynet_runtime.agent import Agent
from skynet_runtime.store import Store


class ProbeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"db"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        self.now = datetime.now(timezone.utc).replace(microsecond=0)
        with patch.dict("os.environ",{"TELEGRAM_ALLOWED_USER_IDS":"42","TELEGRAM_BOT_TOKEN":"test",
                       "SKYNET_PROJECT_FEED":"1"},clear=True):
            self.s = Settings.from_env()
        self.live = replace(self.s, probe_model=True, openai_model="test",openai_api_key="test",
                            daily_budget_usd=1,monthly_budget_usd=1,input_usd_per_1m=1,output_usd_per_1m=1)
        self.model = Mock()
        self.model.complete.return_value = '["email","duplicate","ok","duplicate"]'

    def feed(self,detail="Дубли email. Посторонний текст 987654"):
        body = f"""<rss><channel><item><title>Проверить выгрузку CRM</title>
          <description>{detail}</description><pubDate>{format_datetime(self.now)}</pubDate>
          <link>https://www.fl.ru/projects/12/job.html</link></item></channel></rss>"""
        _,_,cards = market.parse(body.encode(),self.now)
        self.store.update_market(lambda d:d.update(cards=cards,status="ok",latest=list(cards),
            success=int(self.now.timestamp()),blocked=False) or True,"fl")
        sales.update(self.store,self.s,self.now)
        return probe.schedule(self.store,self.s,self.now)

    def test_complete_local_cycle_with_restart(self):
        with patch("socket.socket",side_effect=AssertionError):
            ids = self.feed()
            self.assertEqual(len(ids),1)
            job = self.store.next_job()
            self.assertEqual(job["lane"],"delivery")
            result = Agent(self.model,self.store,self.s).run_job(job)
            self.assertIn("план — локально",result)
            self.assertIn("повтор адреса",result)
            self.assertNotIn("987654",str(job)+result)
            self.assertTrue(self.store.finish_job(job["id"],result,job["lease_generation"],[42]))
            other = Store(self.path)
            self.addCleanup(other.close)
            self.assertEqual(probe.schedule(other,self.s,self.now),ids)
            self.assertIn("подтверждено 1 из 1",probe.overview(other,self.s,42,self.now))
            self.assertIsNone(other.next_job())
            self.assertIsNone(other.claim_notification())
            self.assertIsNone(other.get_owner_job(ids[0],43))
            self.assertIn(f"/result {ids[0]}",sales.panel(other,self.s,42,now=self.now))
            self.assertEqual(other.usage_today(),(0,0))
            self.model.complete.assert_not_called()

    def test_unrelated_duplicates_and_skipped_work_are_not_success(self):
        self.assertEqual(probe.signals("дубликаты артикулов и пустые телефоны"),[])
        self.assertEqual(probe.signals("пропуски суммы"),["missing","amount"])
        self.feed()
        job = self.store.next_job()
        self.store.finish_job(job["id"],"Проверка пропущена.",job["lease_generation"],[42])
        self.assertIn("подтверждено 0 из 1",probe.overview(self.store,self.s,42,self.now))
        self.assertIn("пропущено",sales.panel(self.store,self.s,42,now=self.now))

    def test_opt_in_and_anonymous_model_input(self):
        self.feed()
        job = self.store.next_job()
        for config in (replace(self.live,probe_model=False),replace(self.live,monthly_budget_usd=0)):
            probe.execute(self.store,config,job,self.model,lambda:self.now)
        self.model.complete.assert_not_called()
        result = probe.execute(self.store,self.live,job,self.model,lambda:self.now)
        self.model.complete.assert_called_once_with(probe.SYSTEM,'{"required": ["duplicate", "email"]}')
        self.assertIn("план — модель",result)
        self.assertIn("повтор адреса — 2, 4",result)

    def test_no_model_for_stale_paused_or_changed_selection(self):
        self.feed()
        job = self.store.next_job()
        for dt in (self.now+timedelta(hours=1), self.now+timedelta(days=1)):
            self.assertIn("пропущена",probe.execute(self.store,self.live,job,self.model,lambda:dt))
        self.store.set_paused(True)
        self.assertFalse(probe.schedule(self.store,self.live,self.now))
        self.assertIn("пропущена",probe.execute(self.store,self.live,job,self.model))
        self.store.set_paused(False)
        self.assertFalse(self.feed("Только описание"))
        self.assertIn("пропущена",probe.execute(self.store,self.live,job,self.model))
        self.model.complete.assert_not_called()

    def test_recheck_after_planning(self):
        self.feed()
        job = self.store.next_job()
        def pause(*args):
            self.store.set_paused(True)
            return "[]"
        self.model.complete.side_effect = pause
        with patch.object(probe,"verify",side_effect=AssertionError):
            self.assertIn("остановлена",probe.execute(self.store,self.live,job,self.model))

    def test_model_cannot_inject_or_drop_checks(self):
        for bad in ('["duplicate","ok","ok","ok"]','["ok","ok","ok","run"]',
                    '{"cmd":"send"}','[1,2,3,4]',"x"*513,RuntimeError("budget")):
            model = Mock()
            model.complete.side_effect = [bad]
            rows, label = probe.plan(["duplicate"],model)
            self.assertEqual(label,"локально")
            self.assertEqual(rows.count("duplicate"),2)
            probe.verify(rows)
            self.assertEqual(model.complete.call_count,1)

    def test_reject_incorrect_worker_output(self):
        rows,_ = probe.plan(list(probe.PATTERNS),None)
        probe.verify(rows)
        with patch("pilots.crm_audit.audit",return_value="record;checks\n1;ok"):
            with self.assertRaises(RuntimeError):
                probe.verify(rows)
