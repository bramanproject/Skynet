import os
import tempfile
import unittest
from skynet_runtime.store import Store
from skynet_runtime.owner_control import OwnerControl


class OwnerControlTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "owner.sqlite3"))
        self.control = OwnerControl(self.store, {123, 456})

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_channels_share_queue_and_owner_results(self):
        a = self.control.submit_message(123, "first", channel="telegram", request_id="1", telegram_chat_id=123)
        b = self.control.submit_message(123, "second", channel="web", request_id="1")
        self.assertNotEqual(a, b)
        self.assertEqual(b, self.control.submit_message(123, "retry", channel="web", request_id="1"))
        job = self.store.next_job()
        self.assertEqual(job["id"], a)
        self.assertTrue(self.store.finish_job(a, "answer", job["lease_generation"]))
        self.assertEqual(self.control.get_result(123, a)["result"], "answer")
        self.assertIsNone(self.control.get_result(456, a))
        with self.assertRaises(PermissionError):
            self.control.get_result(999, a)

    def test_identity_and_channel_validated(self):
        with self.assertRaises(PermissionError):
            self.control.submit_message(999, "test", channel="web", request_id="1")
        with self.assertRaises(PermissionError):
            self.control.submit_message(123, "test", channel="telegram", request_id="1", telegram_chat_id=456)
        with self.assertRaises(ValueError):
            self.control.submit_message(123, "test", channel="web", request_id="1", telegram_chat_id=123)
        self.assertIsNone(self.store.next_job())

    def test_partition_keeps_all_three_tracks_independent(self):
        for lane in ("revenue", "delivery", "revenue", "delivery", "research", "engineering", "core", "core"):
            self.store.enqueue("task", {}, lane=lane)
        jobs = [self.store.next_job(owner_reserve=1) for _ in range(4)]
        self.assertTrue(all(jobs))
        lanes = [j["lane"] for j in jobs]
        self.assertEqual(sum(x in {"revenue", "delivery"} for x in lanes), 2)
        self.assertEqual(lanes.count("core"), 1)
        self.assertEqual(sum(x in {"research", "engineering"} for x in lanes), 1)
        self.assertIsNone(self.store.next_job(owner_reserve=1))

    def test_owner_slot_is_available_when_background_and_sales_busy(self):
        for lane in ("revenue", "delivery", "revenue", "research", "engineering"):
            self.store.enqueue("task", {}, lane=lane)
        for _ in range(3):
            self.assertIsNotNone(self.store.next_job(owner_reserve=1))
        self.assertIsNone(self.store.next_job(owner_reserve=1))
        owner_job = self.control.submit_message(123, "hello", channel="web", request_id="2")
        self.assertEqual(self.store.next_job(owner_reserve=1)["id"], owner_job)

    def test_history_is_owner_scoped_bounded_and_cross_channel(self):
        from unittest.mock import Mock
        from skynet_runtime.agent import Agent
        first = self.control.submit_message(123, "first decision", channel="telegram", request_id="1", telegram_chat_id=123)
        job = self.store.next_job()
        self.store.finish_job(first, "saved answer", job["lease_generation"])
        foreign = self.control.submit_message(456, "foreign secret", channel="web", request_id="1")
        job = self.store.next_job()
        self.store.finish_job(foreign, "foreign reply", job["lease_generation"])
        current = self.control.submit_message(123, "continue", channel="web", request_id="2")
        job = self.store.next_job()
        self.assertEqual(job["id"], current)
        self.assertEqual(self.store.recent_owner_dialogue(123, current), [{"user": "first decision", "assistant": "saved answer"}])
        model = Mock()
        model.complete.return_value = "continued"
        self.assertEqual(Agent(model, self.store).run_job(job), "continued")
        prompt = model.complete.call_args.args[1]
        self.assertIn("first decision", prompt)
        self.assertIn("saved answer", prompt)
        self.assertIn("continue", prompt)
        self.assertNotIn("foreign secret", prompt)
        self.assertNotIn("foreign reply", prompt)
