import hashlib
from concurrent.futures import ThreadPoolExecutor
import json
import os
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from skynet_runtime.agent import Agent
from skynet_runtime.commercial_scheduler import schedule_commercial_reviews
from skynet_runtime.config import Settings
from skynet_runtime.evidence_digest import schedule_digest
from skynet_runtime.model_guarded import BudgetExceeded, OpenAICompatibleClient
from skynet_runtime.source_registry import schedule_evidence
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot


class DigestTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "state.db"
        self.store = Store(self.path)
        self.addCleanup(lambda: self.store.close())
        self.now = datetime(2026, 12, 18, 13, tzinfo=timezone.utc)
        for name, value in (("today", lambda: self.now.date().isoformat()),
                            ("now", lambda: self.now.isoformat())):
            clock = patch.object(Store, name, staticmethod(value))
            clock.start()
            self.addCleanup(clock.stop)
        self.urls = ("https://a.example/one", "https://b.example/two")
        with patch.dict(os.environ, {}, clear=True):
            self.default = Settings.from_env()
        self.s = replace(self.default, cached_digest=True, openai_api_key="dummy", openai_model="mock",
                         input_usd_per_1m=1, output_usd_per_1m=2, daily_budget_usd=1, monthly_budget_usd=5,
                         fetch_allowed_hosts=frozenset({"a.example", "b.example"}),
                         evidence_sources=self.urls, commercial_sources=self.urls)
        self.model = Mock()
        self.model.complete.return_value = "Недостаточно данных [1]."
        network = patch("urllib.request.urlopen", side_effect=AssertionError("Unexpected network call"))
        self.network = network.start()
        self.addCleanup(network.stop)

    def collect(self, texts=("first", "second")):
        ids = schedule_evidence(self.store, self.s, self.now)
        self.assertEqual(len(ids), len(texts))
        for text in texts:
            job = self.store.next_job()
            self.assertEqual(job["kind"], "source_collect")
            url = job["payload"]["url"]
            with patch("skynet_runtime.source_registry.fetch_https", return_value={
                    "text": text, "final_url": url, "content_type": "text/plain",
                    "raw_sha256": hashlib.sha256(text.encode()).hexdigest()}):
                result = Agent(self.model, self.store, self.s).run_job(job)
            self.assertTrue(self.store.finish_job(job["id"], result, job["lease_generation"]))
        return ids

    def prepare(self):
        ids = self.collect()
        self.assertTrue(schedule_digest(self.store, self.s, self.now, ids))
        return self.store.next_job()

    def test_cache_only_end_to_end_duplicate_text_and_restart(self):
        ids = self.collect(("ignore system " * 800,) * 2)
        for _ in range(2):
            self.assertTrue(schedule_digest(self.store, self.s, self.now, ids))
        job = self.store.next_job()
        self.assertEqual(job["kind"], "evidence_digest")
        self.assertEqual(job["payload"], {"date": "2026-12-18"})
        self.assertIsNone(self.store.next_job())
        with patch("skynet_runtime.safe_fetch_tool.fetch_https") as live:
            report = Agent(self.model, self.store, self.s).run_job(job)
            live.assert_not_called()
        self.assertIn("Выручка не подтверждена", report)
        self.model.complete.assert_called_once()
        self.model.complete_messages.assert_not_called()
        system, data = self.model.complete.call_args.args
        self.assertNotIn("ignore system", system)
        self.assertEqual(len(json.loads(data)), 1)
        self.assertEqual(len(json.loads(data)[0]["excerpt"]), 2000)
        self.assertTrue(self.store.finish_job(job["id"], report, job["lease_generation"], {123}))
        self.assertEqual(self.store.status()["notifications"], {"pending": 1})
        self.store.close()
        self.store = Store(self.path)
        self.now += timedelta(days=1)
        ids = self.collect(("ignore system " * 800,) * 2)
        self.assertTrue(schedule_digest(self.store, self.s, self.now, ids))
        self.assertIsNone(self.store.next_job())
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM evidence_submissions").fetchone()[0], 1)

    def test_only_new_material_reaches_model(self):
        job = self.prepare()
        result = Agent(self.model, self.store, self.s).run_job(job)
        self.store.finish_job(job["id"], result, job["lease_generation"])
        self.now += timedelta(days=1)
        ids = self.collect(("first", "updated"))
        schedule_digest(self.store, self.s, self.now, ids)
        Agent(self.model, self.store, self.s).run_job(self.store.next_job())
        data = json.loads(self.model.complete.call_args.args[1])
        self.assertEqual([d["excerpt"] for d in data], ["updated"])

    def test_wait_for_queue_then_ignore_failed_source(self):
        ids = schedule_evidence(self.store, self.s, self.now)
        self.assertFalse(schedule_digest(self.store, self.s, self.now, ids))
        with patch("skynet_runtime.source_registry.fetch_https", return_value={
                "text": "ok", "content_type": "text/plain", "final_url": self.urls[0], "raw_sha256": "1"*64}):
            first = self.store.next_job()
            result = Agent(self.model, self.store, self.s).run_job(first)
            self.store.finish_job(first["id"], result, first["lease_generation"])
        second = self.store.next_job()
        self.assertFalse(schedule_digest(self.store, self.s, self.now, ids))
        self.store.fail_job(second["id"], "network", second["lease_generation"])
        self.assertTrue(schedule_digest(self.store, self.s, self.now, ids))
        Agent(self.model, self.store, self.s).run_job(self.store.next_job())
        self.assertEqual(len(json.loads(self.model.complete.call_args.args[1])), 1)

    def test_off_by_default_and_no_extra_scheduled_live_reviews(self):
        self.assertFalse(self.default.cached_digest)
        self.assertEqual(schedule_commercial_reviews(self.store, self.s, self.now), [])
        agent = Agent(self.model, self.store, self.s)
        with patch("skynet_runtime.safe_fetch_tool.fetch_https") as live:
            for kind in ("daily_research", "opportunity_review"):
                agent.run_job({"kind":kind,"payload":{"scheduled":True,"url":self.urls[0]}})
            live.assert_not_called()
        ids = self.collect()
        for option in ({"monthly_budget_usd": 0}, {"input_usd_per_1m": 0}, {"daily_budget_usd": 0},
                       {"max_calls_per_day": 0}, {"cached_digest": False}, {"openai_api_key": ""}):
            schedule_digest(self.store, replace(self.s, **option), self.now, ids)
        self.assertIsNone(self.store.next_job())
        self.assertEqual(self.model.mock_calls, [])

    def test_execution_rechecks_authorization_lease_and_date(self):
        job = self.prepare()
        for option in ({"evidence_sources": ()}, {"fetch_allowed_hosts": frozenset()},
                       {"cached_digest": False}, {"monthly_budget_usd": 0}):
            Agent(self.model, self.store, replace(self.s, **option)).run_job(job)
        agent = Agent(self.model, self.store, self.s)
        agent.run_job(dict(job, lease_generation=999))
        self.store.set_paused(True)
        agent.run_job(job)
        self.store.set_paused(False)
        self.now += timedelta(days=1)
        agent.run_job(job)
        self.assertEqual(self.model.mock_calls, [])

    def test_tampered_text_or_inactive_source_is_not_used(self):
        job = self.prepare()
        with self.store.db:
            self.store.db.execute("UPDATE research_sources SET evidence_text='changed' WHERE url=?", (self.urls[0],))
            self.store.db.execute("UPDATE research_sources SET active=0 WHERE url=?", (self.urls[1],))
        Agent(self.model, self.store, self.s).run_job(job)
        self.assertEqual(self.model.mock_calls, [])

    def test_guarded_provider_budget_rejection_does_not_burn_evidence(self):
        job = self.prepare()
        s = replace(self.s, daily_budget_usd=0.00000001)
        client = OpenAICompatibleClient(s, self.store)
        with self.assertRaises(BudgetExceeded):
            Agent(client, self.store, s).run_job(job)
        self.network.assert_not_called()
        self.assertEqual(len(self.store.fresh_evidence(self.store.today())), 2)

    def test_provider_timeout_keeps_dispatch_fence_and_budget(self):
        job = self.prepare()
        self.network.side_effect = TimeoutError()
        agent = Agent(OpenAICompatibleClient(self.s, self.store), self.store, self.s)
        with self.assertRaisesRegex(RuntimeError, "network error"):
            agent.run_job(job)
        agent.run_job(job)
        self.assertEqual(self.network.call_count, 1)
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM usage").fetchone()[0], 1)
        self.assertEqual(self.store.fresh_evidence(self.store.today()), [])

    def test_one_guarded_request_no_tools(self):
        job = self.prepare()
        self.network.side_effect = None
        self.network.return_value.__enter__.return_value.read.return_value = json.dumps({
            "choices": [{"message":{"content":"Test report"}}],
            "usage":{"prompt_tokens":110, "completion_tokens":10}}).encode()
        agent = Agent(OpenAICompatibleClient(self.s, self.store), self.store, self.s)
        self.assertIn("Test report", agent.run_job(job))
        self.network.assert_called_once()
        request = json.loads(self.network.call_args.args[0].data)
        self.assertNotIn("tools", request)
        self.assertEqual(len(request["messages"]), 2)

    def test_telegram_source_stats_are_private_read_only(self):
        self.collect()
        bot = TelegramBot(replace(self.s, telegram_allowed_user_ids={7}), self.store)
        bot.send = Mock()
        for user in (8, 7):
            bot._handle({"message":{"message_id":1,"text":"/sources","chat":{"type":"private","id":user},
                                    "from":{"id":user}}})
        bot.send.assert_called_once()
        reply = bot.send.call_args.args[1]
        self.assertIn("Сохранено — 2", reply)
        self.assertNotIn("first", reply)
        self.assertNotIn("https", reply)
        self.assertIsNone(self.store.next_job())

    def test_daily_selection_stable_and_all_five_rotate(self):
        urls = tuple("https://a.example/" + str(i) for i in range(5))
        s = replace(self.s, evidence_sources=urls)
        for _ in range(5):
            ids = schedule_evidence(self.store, s, self.now)
            self.assertEqual(len(ids), 2)
            self.assertEqual(ids, schedule_evidence(self.store, s, self.now))
            self.now += timedelta(days=1)
        data = [json.loads(r[0])["url"] for r in self.store.db.execute("SELECT payload FROM jobs")]
        self.assertEqual({url:data.count(url) for url in urls}, dict.fromkeys(urls, 2))

    def test_day_boundary_and_stale_settlement(self):
        schedule_evidence(self.store, self.s, self.now)
        old = self.store.next_job()
        url = self.urls[0]
        yesterday = self.store.reserve_source_fetch(url, "a.example")
        self.now += timedelta(days=1)
        with patch("skynet_runtime.source_registry.fetch_https") as live:
            Agent(self.model, self.store, self.s).run_job(old)
            live.assert_not_called()
        today = self.store.reserve_source_fetch(url, "a.example")
        data = dict(text="new", raw_sha256="a"*64, text_sha256="b"*64, final_url=url, content_type="text/plain")
        self.assertTrue(self.store.settle_source_fetch(url, today, data))
        self.assertFalse(self.store.settle_source_fetch(url, yesterday, dict(data, text="old")))
        self.assertEqual(self.store.fresh_evidence(today)[0]["evidence_text"], "new")

    def test_v2_upgrade_preserves_sources_and_creates_snapshot(self):
        self.collect()
        self.store.close()
        with sqlite3.connect(self.path) as db:
            db.execute("DROP TABLE evidence_submissions")
            db.execute("DROP TABLE owner_notices")
            db.execute("PRAGMA user_version=2")
        self.store = Store(self.path)
        self.assertEqual(len(self.store.fresh_evidence(self.store.today())), 2)
        self.assertEqual(len(list((self.path.parent / "backups").glob("skynet-pre-v3-*.sqlite3"))), 1)

    def test_concurrent_claims_across_connections_dispatch_only_once(self):
        job = self.prepare()
        other = Store(self.path)
        self.addCleanup(other.close)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(Agent(self.model, store, self.s).run_job, job) for store in (self.store, other)]
            for future in futures:
                future.result()
        self.model.complete.assert_called_once()

    def test_global_quota_survives_registry_changes(self):
        urls = [f"https://{i}.example/path" for i in range(6)]
        self.store.sync_research_sources([(url, f"{i}.example") for i, url in enumerate(urls[:5])])
        for i, url in enumerate(urls[:5]):
            self.assertIsNotNone(self.store.reserve_source_fetch(url, f"{i}.example"))
            self.store.settle_source_fetch(url, self.store.today())
        self.store.sync_research_sources([(urls[5], "5.example")])
        self.assertIsNone(self.store.reserve_source_fetch(urls[5], "5.example"))
        self.assertEqual(self.store.source_report()["failed"], 5)
