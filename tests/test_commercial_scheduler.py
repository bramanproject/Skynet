import os
import tempfile
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from skynet_runtime.store import Store
from skynet_runtime.commercial_scheduler import schedule_commercial_reviews


class CommercialSchedulerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "scheduler.sqlite3")
        self.store = Store(self.path)
        self.settings = SimpleNamespace(
            model_ready=True, daily_budget_usd=0.1, monthly_budget_usd=1.0, max_calls_per_day=4,
            input_usd_per_1m=1, output_usd_per_1m=2, daily_hour_utc=9,
            fetch_allowed_hosts=frozenset({"example.org"}),
            commercial_sources=("https://example.org/public",),
        )
        self.now = datetime(2026, 12, 18, 16, tzinfo=timezone.utc)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_catchup_and_restart_deduplication(self):
        ids = schedule_commercial_reviews(self.store, self.settings, self.now)
        self.assertEqual(len(ids), 1)
        self.store.close()
        self.store = Store(self.path)
        self.assertEqual(schedule_commercial_reviews(self.store, self.settings, self.now), ids)
        job = self.store.next_job()
        self.assertEqual(job["id"], ids[0])
        self.assertEqual(job["kind"], "opportunity_review")
        self.assertEqual(job["lane"], "revenue")
        self.assertTrue(job["payload"]["scheduled"])
        self.assertIsNone(self.store.next_job())

    def test_disabled_when_unfunded_paused_or_too_early(self):
        self.settings.daily_budget_usd = 0
        self.assertEqual(schedule_commercial_reviews(self.store, self.settings, self.now), [])
        self.settings.daily_budget_usd = 0.1
        self.store.set_paused(True)
        self.assertEqual(schedule_commercial_reviews(self.store, self.settings, self.now), [])
        self.store.set_paused(False)
        self.assertEqual(schedule_commercial_reviews(self.store, self.settings, self.now.replace(hour=8)), [])
        self.assertIsNone(self.store.next_job())

    def test_allowlist_and_no_query_strings(self):
        self.settings.commercial_sources = (
            "https://outside.example/source", "https://example.org/private?token=secret",
            "https://example.org/public",
        )
        self.assertEqual(len(schedule_commercial_reviews(self.store, self.settings, self.now)), 1)
        self.assertEqual(self.store.next_job()["payload"]["url"], "https://example.org/public")

    def test_source_limit_and_default_disabled(self):
        self.settings.commercial_sources = ()
        self.assertEqual(schedule_commercial_reviews(self.store, self.settings, self.now), [])
        self.settings.commercial_sources = tuple(f"https://example.org/{i}" for i in range(5))
        self.assertEqual(len(schedule_commercial_reviews(self.store, self.settings, self.now)), 3)
