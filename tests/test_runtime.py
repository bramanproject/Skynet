import io
import os
import tempfile
import unittest
from unittest.mock import patch
from skynet_runtime.config import Settings
from skynet_runtime.model import BudgetExceeded,OpenAICompatibleClient
from skynet_runtime.store import Store

class RuntimeTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.store=Store(os.path.join(self.tmp.name,'test.sqlite3'))
    def tearDown(self):self.store.close();self.tmp.cleanup()
    def settings(self,**overrides):
        env={'OPENAI_API_KEY':'test','OPENAI_MODEL':'test-model','OPENAI_DAILY_BUDGET_USD':'1','OPENAI_MAX_CALLS_PER_DAY':'2','OPENAI_INPUT_USD_PER_1M':'1','OPENAI_OUTPUT_USD_PER_1M':'2','TELEGRAM_ALLOWED_USER_IDS':'123,456'};env.update(overrides)
        with patch.dict(os.environ,env,clear=True):return Settings.from_env()
    def test_settings_allowlist_and_zero_budget(self):
        s=self.settings(OPENAI_DAILY_BUDGET_USD='0');self.assertEqual(s.telegram_allowed_user_ids,frozenset({123,456}));self.assertEqual(s.daily_budget_usd,0)
    def test_queue_lifecycle(self):
        jid=self.store.enqueue('owner_prompt',{'text':'hello'});job=self.store.next_job();self.assertEqual(job['id'],jid);self.store.finish_job(jid,'ok');self.assertEqual(self.store.status()['jobs']['done'],1)
    def test_stale_running_job_is_requeued_and_reclaimed(self):
        jid=self.store.enqueue('owner_prompt',{'text':'recover me'})
        job=self.store.next_job()
        self.assertEqual(job['id'],jid)
        self.store.db.execute("UPDATE jobs SET started_at='2020-01-01T00:00:00+00:00' WHERE id=?",(jid,))
        self.store.db.commit()
        recovered=self.store.next_job()
        self.assertEqual(recovered['id'],jid)
        self.assertEqual(recovered['status'],'running')
        self.assertNotEqual(recovered['started_at'],'2020-01-01T00:00:00+00:00')
    def test_pause_state(self):
        self.assertFalse(self.store.is_paused());self.store.set_paused(True);self.assertTrue(self.store.is_paused());self.store.set_paused(False);self.assertFalse(self.store.is_paused())
    def test_api_blocked_when_budget_zero(self):
        with self.assertRaises(BudgetExceeded):OpenAICompatibleClient(self.settings(OPENAI_DAILY_BUDGET_USD='0'),self.store).complete('system','user')
    def test_api_blocked_when_call_limit_reached(self):
        self.store.add_usage('test-model',10,10,0.01)
        with self.assertRaises(BudgetExceeded):OpenAICompatibleClient(self.settings(OPENAI_MAX_CALLS_PER_DAY='1'),self.store).complete('system','user')
    def test_model_response_size_is_capped(self):
        oversized = io.BytesIO(b' ' * (2 * 1024 * 1024 + 1))
        with patch('urllib.request.urlopen', return_value=oversized):
            with self.assertRaisesRegex(RuntimeError, '2 MiB safety limit'):
                OpenAICompatibleClient(self.settings(),self.store).complete('system','user')
    def test_budget_reservation_counts_pending_calls_atomically(self):
        first=self.store.reserve_usage(0.4,2,1.0)
        self.assertIsNotNone(first)
        second=self.store.reserve_usage(0.4,2,1.0)
        self.assertIsNotNone(second)
        self.assertIsNone(self.store.reserve_usage(0.1,2,1.0))
        self.store.release_usage_reservation(first)
        third=self.store.reserve_usage(0.4,2,1.0)
        self.assertIsNotNone(third)
    def test_budget_reservation_becomes_actual_usage(self):
        reservation=self.store.reserve_usage(0.2,2,1.0)
        self.store.complete_usage_reservation(reservation,'test-model',100,50,0.001)
        self.assertEqual(self.store.usage_today(),(1,0.001))
        self.assertIsNone(self.store.reserve_usage(0.1,1,1.0))
if __name__=='__main__':unittest.main()
