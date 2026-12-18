import os
import tempfile
import unittest

from skynet_runtime.store import Store


class HumanHandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "handoffs.sqlite3"))

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_handoff_stores_only_safe_origin_not_path_or_query(self):
        handoff_id = self.store.create_human_handoff(
            17, 12345, "Example Service",
            "https://example.com/account/verify?token=secret",
            challenge_type="captcha",
            expires_at="2099-01-01T00:00:00+00:00",
        )
        row = self.store.get_human_handoff(handoff_id, 12345)
        self.assertEqual(row["safe_origin"], "https://example.com")
        self.assertEqual(row["challenge_type"], "captcha")
        self.assertNotIn("secret", str(row))
        self.assertIsNone(self.store.get_human_handoff(handoff_id, 99999))

    def test_owner_report_does_not_mark_verification_complete(self):
        handoff_id = self.store.create_human_handoff(
            3, 12345, "Example", "https://example.com/verify",
            expires_at="2099-01-01T00:00:00+00:00",
        )
        self.assertFalse(self.store.report_human_verification(handoff_id, 99999))
        self.assertTrue(self.store.report_human_verification(handoff_id, 12345))
        row = self.store.get_human_handoff(handoff_id, 12345)
        self.assertEqual(row["status"], "owner_reported")
        self.assertIsNone(row["verified_at"])
        self.assertTrue(self.store.confirm_human_verification(handoff_id, "provider-event:abc123"))
        self.assertEqual(self.store.get_human_handoff(handoff_id, 12345)["status"], "verified")

    def test_expired_handoff_cannot_be_reported_or_confirmed(self):
        handoff_id = self.store.create_human_handoff(
            4, 12345, "Example", "https://example.com/verify",
            expires_at="2000-01-01T00:00:00+00:00",
        )
        self.assertFalse(self.store.report_human_verification(handoff_id, 12345))
        self.assertEqual(self.store.expire_human_handoffs(now="2026-12-18T00:00:00+00:00"), 1)
        self.assertEqual(self.store.get_human_handoff(handoff_id, 12345)["status"], "expired")

    def test_expiry_must_be_timezone_aware_iso8601(self):
        for value in ("tomorrow", "2099-01-01T00:00:00"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.store.create_human_handoff(
                        1, 12345, "Example", "https://example.com/verify",
                        expires_at=value,
                    )

    def test_invalid_handoff_urls_are_rejected(self):
        for url in (
            "http://example.com/verify",
            "https://user:pass@example.com/verify",
            "https://example.com:8443/verify",
        ):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    self.store.create_human_handoff(1, 12345, "Example", url)


if __name__ == "__main__":
    unittest.main()
