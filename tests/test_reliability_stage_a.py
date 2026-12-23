import io
import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot


class ReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "runtime.sqlite3")
        self.store = Store(self.path)
        self.settings = SimpleNamespace(telegram_bot_token="test-token", telegram_allowed_user_ids={123}, telegram_ready=True)
        self.bot = TelegramBot(self.settings, self.store)
        self.bot.send = Mock()

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def reopen(self):
        self.store.close()
        self.store = Store(self.path)
        self.bot = TelegramBot(self.settings, self.store)
        self.bot.send = Mock()

    def update(self, update_id, text="hello"):
        return {"update_id": update_id, "message": {"message_id": update_id, "text": text,
                "chat": {"id": 123, "type": "private"}, "from": {"id": 123}}}

    def test_cursor_survives_restart_and_skips_replayed_message(self):
        self.bot._api = Mock(return_value=[self.update(10)])
        self.assertTrue(self.bot.poll_once())
        self.assertEqual(self.bot.offset, 11)
        self.reopen()
        self.bot._api = Mock(return_value=[self.update(10)])
        self.assertTrue(self.bot.poll_once())
        self.assertEqual(self.bot._api.call_args.args[1]["offset"], 11)
        self.bot.send.assert_not_called()
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)

    def test_failed_command_not_acknowledged_until_retried(self):
        self.bot._api = Mock(return_value=[self.update(10), self.update(11)])
        self.bot.send.side_effect = OSError("network")
        self.assertFalse(self.bot.poll_once())
        self.assertEqual(self.bot.offset, 0)
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)
        self.reopen()
        self.bot._api = Mock(return_value=[self.update(10), self.update(11)])
        self.assertTrue(self.bot.poll_once())
        self.assertEqual(self.bot.offset, 12)
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 2)

    def test_poison_update_dead_letter_after_three_failures(self):
        for i in range(3):
            self.bot._api = Mock(return_value=[self.update(10)])
            self.bot.send.side_effect = OSError("network")
            self.bot.poll_once()
            if i < 2:
                self.assertEqual(self.bot.offset, 0)
                self.reopen()
        self.assertEqual(self.bot.offset, 11)
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM events WHERE event='telegram_update_dead_letter'").fetchone()[0], 1)
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)

    def test_invalid_batch_never_advances_cursor(self):
        self.bot._api = Mock(return_value=[self.update(10), {"update_id": True}])
        with self.assertRaises(RuntimeError):
            self.bot.poll_once()
        self.assertEqual(self.store.telegram_offset(self.bot.bot_key), 0)
        self.assertIsNone(self.store.next_job())

    def test_oversize_telegram_response_rejected(self):
        with patch("urllib.request.urlopen", return_value=io.BytesIO(b"x"*(2*1024*1024+1))):
            with self.assertRaisesRegex(RuntimeError, "2 MiB"):
                self.bot._api("getUpdates")

    def test_model_task_expiry_is_not_replayed(self):
        jid = self.store.enqueue("owner_prompt", {"text":"request","telegram_user_id":123,"telegram_chat_id":123})
        job = self.store.next_job()
        self.store.db.execute("UPDATE jobs SET started_at='2020-01-01T00:00:00+00:00' WHERE id=?", (jid,))
        self.store.db.commit()
        self.assertIsNone(self.store.next_job(notification_owners={123}))
        self.assertEqual(self.store.get_owner_job(jid,123)["status"], "dead_letter")
        self.assertFalse(self.store.finish_job(jid,"late",job["lease_generation"],{123}))
        self.assertIn("dead_letter",self.store.claim_notification()["message"])

    def test_read_only_retry_is_bounded(self):
        jid = self.store.enqueue("fetch_url", {"url":"https://example.org"})
        for i in range(3):
            job = self.store.next_job()
            self.assertEqual(job["lease_generation"],i+1)
            self.store.db.execute("UPDATE jobs SET started_at='2020-01-01T00:00:00+00:00' WHERE id=?", (jid,))
            self.store.db.commit()
        self.assertIsNone(self.store.next_job())
        self.assertEqual(self.store.status()["jobs"]["dead_letter"],1)

    def test_recently_expired_fetch_obeys_backoff(self):
        from datetime import datetime, timezone, timedelta
        jid = self.store.enqueue("fetch_url", {"url":"https://example.org"})
        self.store.next_job()
        stamp = (datetime.now(timezone.utc)-timedelta(hours=2,seconds=1)).isoformat()
        self.store.db.execute("UPDATE jobs SET started_at=? WHERE id=?", (stamp,jid))
        self.store.db.commit()
        self.assertIsNone(self.store.next_job())
        self.assertEqual(self.store.status()["jobs"]["queued"],1)

    def finish(self, text="result"):
        jid = self.store.enqueue("owner_prompt", {"text":"request","telegram_user_id":123,"telegram_chat_id":123})
        job = self.store.next_job()
        self.assertTrue(self.store.finish_job(jid,text,job["lease_generation"],{123,456}))
        return jid

    def test_outbox_survives_restart_and_retries_without_reexecuting_job(self):
        jid = self.finish()
        self.reopen()
        self.bot.send.side_effect = OSError("network")
        self.assertTrue(self.bot.deliver_one())
        self.assertEqual(self.store.status()["notifications"]["pending"],1)
        self.assertIsNone(self.store.next_job())
        self.store.db.execute("UPDATE notification_outbox SET available_at='2020-01-01T00:00:00+00:00'")
        self.store.db.commit()
        self.reopen()
        self.assertTrue(self.bot.deliver_one())
        self.bot.send.assert_called_once()
        self.assertEqual(self.bot.send.call_args.args[0],123)
        self.assertEqual(self.store.status()["notifications"]["sent"],1)
        self.assertEqual(self.store.get_owner_job(jid,123)["result"],"result")

    def test_notification_failure_rolls_back_job_completion(self):
        jid = self.store.enqueue("owner_prompt", {"telegram_user_id":123,"telegram_chat_id":123})
        job = self.store.next_job()
        with patch.object(self.store,"_queue_job_notifications",side_effect=RuntimeError("simulated")):
            with self.assertRaises(RuntimeError):
                self.store.finish_job(jid,"result",job["lease_generation"],{123})
        self.assertEqual(self.store.get_owner_job(jid,123)["status"],"running")
        self.assertIsNone(self.store.claim_notification())

    def test_stale_notification_sender_cannot_mark_new_attempt(self):
        self.finish()
        first = self.store.claim_notification()
        self.store.db.execute("UPDATE notification_outbox SET lease_until='2020-01-01T00:00:00+00:00'")
        self.store.db.commit()
        second = self.store.claim_notification()
        self.assertEqual(second["attempts"],2)
        self.assertFalse(self.store.settle_notification(first["id"],first["attempts"],success=True))
        self.assertTrue(self.store.settle_notification(second["id"],second["attempts"],success=True))

    def test_revoked_owner_never_receives_notification(self):
        self.finish()
        self.settings.telegram_allowed_user_ids = {456}
        self.assertTrue(self.bot.deliver_one())
        self.bot.send.assert_not_called()
        self.assertEqual(self.store.status()["notifications"]["dead_letter"],1)

    def test_notification_retry_ceiling(self):
        self.finish()
        self.bot.send.side_effect = OSError("network")
        for _ in range(5):
            self.assertTrue(self.bot.deliver_one())
            self.store.db.execute("UPDATE notification_outbox SET available_at='2020-01-01T00:00:00+00:00'")
            self.store.db.commit()
        self.assertFalse(self.bot.deliver_one())
        self.assertEqual(self.store.status()["notifications"]["dead_letter"],1)
