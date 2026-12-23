import os
import tempfile
import unittest
import sqlite3
from concurrent.futures import ThreadPoolExecutor

from skynet_runtime.store import Store


class CompanyPortfolioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "company.sqlite3"))

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_workstreams_are_persisted_and_filterable_by_portfolio(self):
        self.store.create_workstream(
            "sales-pipeline", "commercial", "Revenue & Sales",
            "Find customers", "Build a repeatable qualified-lead pipeline", priority=10,
        )
        self.store.create_workstream(
            "model-lab", "technology", "AI Research & Model Lab",
            "Benchmark open models", "Compare quality and cost before any GPU proposal", priority=50,
        )
        commercial = self.store.list_workstreams(portfolio="commercial")
        self.assertEqual([x["workstream_id"] for x in commercial], ["sales-pipeline"])
        self.assertTrue(self.store.set_workstream_status("sales-pipeline", "paused"))
        self.assertEqual(self.store.list_workstreams(status="paused")[0]["workstream_id"], "sales-pipeline")

    def test_investment_proposal_requires_explicit_owner_decision(self):
        proposal_id = self.store.create_investment_proposal(
            title="Self-hosted model pilot",
            hypothesis="A small open model may reduce cost per successful task",
            baseline="Current external API cost and task quality",
            alternatives=["Keep current API", "Use a cheaper hosted model"],
            one_time_cost_minor=0,
            recurring_cost_minor=0,
            currency="USD",
            success_criteria="Beat baseline cost without lowering task quality",
            stop_conditions="Stop if quality regresses or spend exceeds approved cap",
            deadline="2027-01-15T12:00:00-05:00",
        )
        proposal = self.store.list_investment_proposals(status="proposed")[0]
        self.assertEqual(proposal["id"], proposal_id)
        self.assertEqual(proposal["status"], "proposed")
        self.assertIsNone(proposal["owner_decision"])
        with self.assertRaises(ValueError):
            self.store.decide_investment_proposal(proposal_id, "approved", "")
        self.assertTrue(self.store.decide_investment_proposal(proposal_id, "deferred", "Wait for benchmark evidence"))
        self.assertEqual(self.store.list_investment_proposals()[0]["status"], "deferred")
        self.assertFalse(self.store.decide_investment_proposal(proposal_id, "approved", "Later approval cannot overwrite"))

    def test_investment_proposal_rejects_naive_deadline_and_negative_cost(self):
        args = dict(
            title="Test", hypothesis="Hypothesis", baseline="Baseline",
            alternatives=["Alternative"], one_time_cost_minor=0,
            recurring_cost_minor=0, currency="USD",
            success_criteria="Criterion", stop_conditions="Stop",
        )
        with self.assertRaises(ValueError):
            self.store.create_investment_proposal(**args, deadline="2027-01-15T12:00:00")
        args["one_time_cost_minor"] = -1
        with self.assertRaises(ValueError):
            self.store.create_investment_proposal(**args)

    def test_lane_claim_preserves_capacity_for_waiting_commercial_work(self):
        self.store.enqueue("research", {}, lane="research", priority=1)
        self.store.enqueue("engineering", {}, lane="engineering", priority=1)
        self.store.enqueue("ops", {}, lane="operations", priority=1)
        revenue_id = self.store.enqueue("sales", {}, lane="revenue", priority=100)

        first = self.store.next_job(max_active=4, commercial_reserve=2)
        second = self.store.next_job(max_active=4, commercial_reserve=2)
        third = self.store.next_job(max_active=4, commercial_reserve=2)

        self.assertEqual(first["lane"], "research")
        self.assertEqual(second["lane"], "engineering")
        self.assertEqual(third["id"], revenue_id)
        self.assertEqual(third["lane"], "revenue")


    def test_owner_can_list_only_their_jobs_and_cancel_only_queued_jobs(self):
        owned_running = self.store.enqueue(
            "owner_prompt", {"telegram_user_id": 111, "text": "running"}, lane="core"
        )
        owned_queued = self.store.enqueue(
            "owner_prompt", {"telegram_user_id": 111, "text": "queued"}, lane="core"
        )
        other_user = self.store.enqueue(
            "owner_prompt", {"telegram_user_id": 222, "text": "private"}, lane="core"
        )
        self.store.next_job(max_active=4, commercial_reserve=0)
        tasks = self.store.list_owner_jobs(111)
        self.assertEqual({task["id"] for task in tasks}, {owned_queued, owned_running})
        self.assertNotIn(other_user, {task["id"] for task in tasks})
        self.assertFalse(self.store.cancel_owner_job(owned_queued, 222))
        self.assertTrue(self.store.cancel_owner_job(owned_queued, 111))
        self.assertFalse(self.store.cancel_owner_job(owned_running, 111))
        statuses = {task["id"]: task["status"] for task in self.store.list_owner_jobs(111)}
        self.assertEqual(statuses[owned_queued], "cancelled")
        self.assertEqual(statuses[owned_running], "running")

    def test_legacy_jobs_schema_is_migrated_additively(self):
        legacy_path = os.path.join(self.tmp.name, "legacy.sqlite3")
        legacy = sqlite3.connect(legacy_path)
        legacy.execute("CREATE TABLE jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL,payload TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'queued',created_at TEXT NOT NULL,started_at TEXT,finished_at TEXT,result TEXT,error TEXT)")
        legacy.commit()
        legacy.close()
        migrated = Store(legacy_path)
        try:
            columns = {row["name"] for row in migrated.db.execute("PRAGMA table_info(jobs)").fetchall()}
            self.assertTrue({"lane", "priority", "workstream_id", "idempotency_key"}.issubset(columns))
            job_id = migrated.enqueue("legacy-safe", {}, lane="core")
            self.assertEqual(migrated.next_job()["id"], job_id)
        finally:
            migrated.close()

    def test_concurrent_claims_respect_lane_capacity(self):
        for index in range(8):
            self.store.enqueue("sales", {"n": index}, lane="revenue")
        with ThreadPoolExecutor(max_workers=8) as pool:
            claimed = list(pool.map(
                lambda _: self.store.next_job(max_active=8, commercial_reserve=0),
                range(8),
            ))
        jobs = [job for job in claimed if job is not None]
        self.assertEqual(len(jobs), 2)
        self.assertEqual(len({job["id"] for job in jobs}), 2)
        self.assertTrue(all(job["lane"] == "revenue" for job in jobs))

    def test_commercial_capacity_reserved_before_arrival(self):
        for lane in ("research", "engineering", "operations", "core"):
            self.store.enqueue("task", {}, lane=lane)
        self.assertIsNotNone(self.store.next_job())
        self.assertIsNotNone(self.store.next_job())
        self.assertIsNone(self.store.next_job())
        sales = self.store.enqueue("sales", {}, lane="revenue")
        self.assertEqual(self.store.next_job()["id"], sales)

    def test_saturated_lane_cannot_hide_eligible_job(self):
        self.store.enqueue("research", {}, lane="research", priority=0)
        self.store.next_job()
        for _ in range(130):
            self.store.enqueue("research", {}, lane="research", priority=1)
        sales = self.store.enqueue("sales", {}, lane="revenue", priority=900)
        self.assertEqual(self.store.next_job()["id"], sales)

    def test_paused_workstream_blocks_claim_until_resumed(self):
        self.store.create_workstream("sales", "commercial", "Sales", "Pilot", "Find opportunities")
        self.store.set_workstream_status("sales", "paused")
        sales = self.store.enqueue("sales", {}, lane="revenue", workstream_id="sales")
        self.assertIsNone(self.store.next_job())
        self.store.set_workstream_status("sales", "active")
        self.assertEqual(self.store.next_job()["id"], sales)
        with self.assertRaises(ValueError):
            self.store.enqueue("missing", {}, workstream_id="unknown")

    def test_idempotency_across_independent_connections(self):
        other = Store(self.store.path)
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                ids = list(pool.map(lambda store: store.enqueue("task", {}, idempotency_key="same"), [self.store, other]))
            self.assertEqual(ids[0], ids[1])
            self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)
        finally:
            other.close()

    def test_enqueue_idempotency_and_lane_validation(self):
        first = self.store.enqueue("owner_prompt", {"text": "hello"}, lane="core", idempotency_key="tg:123:456")
        duplicate = self.store.enqueue("owner_prompt", {"text": "duplicate"}, lane="core", idempotency_key="tg:123:456")
        self.assertEqual(first, duplicate)
        with self.assertRaises(ValueError):
            self.store.enqueue("task", {}, lane="unrestricted")


if __name__ == "__main__":
    unittest.main()
