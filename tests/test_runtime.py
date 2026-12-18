import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch
from skynet_runtime.config import Settings
from skynet_runtime.model_guarded import BudgetExceeded, OpenAICompatibleClient
from skynet_runtime.store import Store


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "test.sqlite3"))

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def settings(self, **overrides):
        env = {
            "OPENAI_API_KEY": "test",
            "OPENAI_MODEL": "test-model",
            "OPENAI_DAILY_BUDGET_USD": "1",
            "OPENAI_MONTHLY_BUDGET_USD": "10",
            "OPENAI_MAX_CALLS_PER_DAY": "2",
            "OPENAI_INPUT_USD_PER_1M": "1",
            "OPENAI_OUTPUT_USD_PER_1M": "2",
            "TELEGRAM_ALLOWED_USER_IDS": "123,456",
        }
        env.update(overrides)
        with patch.dict(os.environ, env, clear=True):
            return Settings.from_env()

    def reservation_count(self):
        return self.store.db.execute("SELECT COUNT(*) FROM model_reservations").fetchone()[0]

    def test_settings_allowlist_and_zero_budget(self):
        settings = self.settings(OPENAI_DAILY_BUDGET_USD="0")
        self.assertEqual(settings.telegram_allowed_user_ids, frozenset({123, 456}))
        self.assertEqual(settings.daily_budget_usd, 0)

    def test_funded_model_readiness_fails_closed_for_nonfinite_budget(self):
        for value in ("NaN", "Infinity", "-Infinity", "0"):
            self.assertFalse(self.settings(OPENAI_DAILY_BUDGET_USD=value).funded_model_ready)
        self.assertTrue(self.settings().funded_model_ready)
        self.assertFalse(self.settings(OPENAI_INPUT_USD_PER_1M="0").funded_model_ready)
        self.assertEqual(self.settings(TELEGRAM_ALLOWED_USER_IDS="0,123,²").telegram_allowed_user_ids, frozenset({123}))

    def test_monthly_budget_disabled_by_default(self):
        client = OpenAICompatibleClient(self.settings(OPENAI_MONTHLY_BUDGET_USD="0"), self.store)
        with patch("urllib.request.urlopen") as network:
            with self.assertRaises(BudgetExceeded):
                client.complete("system", "user")
            network.assert_not_called()

    def test_monthly_budget_includes_previous_days_and_reservations(self):
        with patch.object(self.store, "today", return_value="2026-12-01"):
            self.store.add_usage("test-model", 10, 10, 0.6)
        with patch.object(self.store, "today", return_value="2026-12-18"):
            self.assertIsNotNone(self.store.reserve_usage(0.3, 5, 1.0, 1.0))
            self.assertIsNone(self.store.reserve_usage(0.2, 5, 1.0, 1.0))
        with patch.object(self.store, "today", return_value="2027-01-01"):
            self.assertIsNotNone(self.store.reserve_usage(0.2, 5, 1.0, 1.0))

    def test_queue_lifecycle(self):
        job_id = self.store.enqueue("owner_prompt", {"text": "hello"})
        job = self.store.next_job()
        self.assertEqual(job["id"], job_id)
        self.assertTrue(self.store.finish_job(job_id, "ok", job["lease_generation"]))
        self.assertEqual(self.store.status()["jobs"]["done"], 1)

    def test_claimed_job_payload_is_decoded(self):
        job_id = self.store.enqueue("owner_prompt", {
            "text": "hello",
            "telegram_chat_id": 123,
            "telegram_user_id": 123,
        })
        job = self.store.next_job()
        self.assertEqual(job["id"], job_id)
        self.assertIsInstance(job["payload"], dict)
        self.assertEqual(job["payload"]["text"], "hello")
        self.assertEqual(job["payload"]["telegram_chat_id"], 123)

    def test_stale_running_job_is_requeued_and_reclaimed(self):
        job_id = self.store.enqueue("fetch_url", {"url": "https://example.org"})
        job = self.store.next_job()
        self.assertEqual(job["id"], job_id)
        self.store.db.execute(
            "UPDATE jobs SET started_at='2020-01-01T00:00:00+00:00' WHERE id=?",
            (job_id,),
        )
        self.store.db.commit()
        recovered = self.store.next_job()
        self.assertEqual(recovered["id"], job_id)
        self.assertEqual(recovered["status"], "running")
        self.assertNotEqual(recovered["started_at"], "2020-01-01T00:00:00+00:00")

    def test_active_job_lease_renewal_prevents_false_recovery(self):
        job_id = self.store.enqueue("owner_prompt", {"text": "long task"})
        job = self.store.next_job()
        self.store.db.execute(
            "UPDATE jobs SET started_at='2020-01-01T00:00:00+00:00' WHERE id=?",
            (job_id,),
        )
        self.store.db.commit()
        self.assertTrue(self.store.renew_job_lease(job_id, job["lease_generation"]))
        self.assertIsNone(self.store.next_job())
        started_at = self.store.db.execute(
            "SELECT started_at FROM jobs WHERE id=?", (job_id,)
        ).fetchone()[0]
        self.assertNotEqual(started_at, "2020-01-01T00:00:00+00:00")

    def test_completed_job_lease_cannot_be_renewed(self):
        job_id = self.store.enqueue("owner_prompt", {"text": "done"})
        job = self.store.next_job()
        self.store.finish_job(job_id, "done", job["lease_generation"])
        self.assertFalse(self.store.renew_job_lease(job_id, job["lease_generation"]))

    def test_expired_worker_cannot_overwrite_reclaimed_job(self):
        job_id = self.store.enqueue("fetch_url", {"url": "https://example.org"})
        stale = self.store.next_job()
        self.store.db.execute("UPDATE jobs SET started_at='2020-01-01T00:00:00+00:00' WHERE id=?", (job_id,))
        self.store.db.commit()
        recovered = self.store.next_job()
        self.assertGreater(recovered["lease_generation"], stale["lease_generation"])
        self.assertFalse(self.store.renew_job_lease(job_id, stale["lease_generation"]))
        self.assertFalse(self.store.finish_job(job_id, "stale", stale["lease_generation"]))
        self.assertFalse(self.store.fail_job(job_id, "stale error", stale["lease_generation"]))
        self.assertTrue(self.store.finish_job(job_id, "current", recovered["lease_generation"]))
        row = self.store.db.execute("SELECT status,result FROM jobs WHERE id=?", (job_id,)).fetchone()
        self.assertEqual((row["status"], row["result"]), ("done", "current"))

    def test_pause_state(self):
        self.assertFalse(self.store.is_paused())
        self.store.set_paused(True)
        self.assertTrue(self.store.is_paused())
        self.store.set_paused(False)
        self.assertFalse(self.store.is_paused())

    def test_api_blocked_when_budget_zero(self):
        client = OpenAICompatibleClient(self.settings(OPENAI_DAILY_BUDGET_USD="0"), self.store)
        with self.assertRaises(BudgetExceeded):
            client.complete("system", "user")

    def test_api_blocked_when_call_limit_reached(self):
        self.store.add_usage("test-model", 10, 10, 0.01)
        client = OpenAICompatibleClient(self.settings(OPENAI_MAX_CALLS_PER_DAY="1"), self.store)
        with self.assertRaises(BudgetExceeded):
            client.complete("system", "user")

    def test_model_response_size_is_capped_and_reservation_released(self):
        oversized = io.BytesIO(b" " * (2 * 1024 * 1024 + 1))
        with patch("urllib.request.urlopen", return_value=oversized):
            client = OpenAICompatibleClient(self.settings(), self.store)
            with self.assertRaisesRegex(RuntimeError, "2 MiB safety limit"):
                client.complete("system", "user")
        self.assertEqual(self.reservation_count(), 0)

    def test_reservation_denial_prevents_network_request(self):
        client = OpenAICompatibleClient(
            self.settings(OPENAI_DAILY_BUDGET_USD="0.0001"), self.store
        )
        with patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(BudgetExceeded):
                client.complete("system", "user")
            urlopen.assert_not_called()
        self.assertEqual(self.reservation_count(), 0)

    def test_failed_network_request_counts_uncertain_cost(self):
        client = OpenAICompatibleClient(self.settings(), self.store)
        with patch("urllib.request.urlopen", side_effect=OSError("network down")):
            with self.assertRaises(RuntimeError):
                client.complete("system", "user")
        self.assertEqual(self.reservation_count(), 0)
        self.assertEqual(self.store.usage_today()[0], 1)
        self.assertGreater(self.store.usage_today()[1], 0)

    def test_successful_call_converts_reservation_to_actual_usage(self):
        payload = {
            "choices": [{"message": {"content": "hello"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }
        response = io.BytesIO(json.dumps(payload).encode())
        client = OpenAICompatibleClient(self.settings(), self.store)
        with patch("urllib.request.urlopen", return_value=response):
            self.assertEqual(client.complete("system", "user"), "hello")
        self.assertEqual(self.reservation_count(), 0)
        calls, cost = self.store.usage_today()
        self.assertEqual(calls, 1)
        self.assertAlmostEqual(cost, 0.00002)

    def test_budget_reservation_counts_pending_calls_atomically(self):
        first = self.store.reserve_usage(0.4, 2, 1.0, 10.0)
        self.assertIsNotNone(first)
        second = self.store.reserve_usage(0.4, 2, 1.0, 10.0)
        self.assertIsNotNone(second)
        self.assertIsNone(self.store.reserve_usage(0.1, 2, 1.0, 10.0))
        self.store.release_usage_reservation(first)
        third = self.store.reserve_usage(0.4, 2, 1.0, 10.0)
        self.assertIsNotNone(third)

    def test_budget_reservation_becomes_actual_usage(self):
        reservation = self.store.reserve_usage(0.2, 2, 1.0, 10.0)
        self.store.complete_usage_reservation(reservation, "test-model", 100, 50, 0.001)
        self.assertEqual(self.store.usage_today(), (1, 0.001))
        self.assertIsNone(self.store.reserve_usage(0.1, 1, 1.0, 10.0))


if __name__ == "__main__":
    unittest.main()
