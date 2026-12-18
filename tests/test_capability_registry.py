import os
import tempfile
import unittest

from skynet_runtime.store import Store


class CapabilityRegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "registry.sqlite3"))

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_register_and_search_capability_before_proposing_duplicate(self):
        self.store.register_capability(
            "safe-fetch", "Safe HTTPS Fetch", "Read allowlisted public HTTPS sources",
            "1.0.0", status="active", permissions=["network:allowlisted_https"],
            dependencies=["safe_fetch"], test_evidence="CI run 114",
        )
        found = self.store.find_capabilities("HTTPS")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["capability_id"], "safe-fetch")
        self.assertEqual(found[0]["status"], "active")

    def test_capability_update_keeps_single_registry_record(self):
        self.store.register_capability("safe-fetch", "Safe Fetch", "Read public sources", "1.0")
        self.store.register_capability("safe-fetch", "Safe Fetch", "Read public sources safely", "1.1", status="reviewed")
        rows = self.store.find_capabilities("safe-fetch")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["version"], "1.1")
        self.assertEqual(rows[0]["status"], "reviewed")

    def test_invalid_capability_status_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "status"):
            self.store.register_capability("x", "X", "Example", "1", status="auto-deploy")

    def test_proposals_are_ranked_by_recurrence(self):
        self.store.propose_capability("calendar-sync", "Calendar sync", "Need calendar connector", recurrence_count=2)
        self.store.propose_capability("invoice-reader", "Invoice reader", "Need invoice extraction", recurrence_count=9)
        rows = self.store.list_capability_proposals()
        self.assertEqual(rows[0]["capability_id"], "invoice-reader")

    def test_expiring_research_is_excluded_and_can_be_pruned(self):
        self.store.record_knowledge(
            "news-old", "Temporary news", "research_news", "Short-lived update",
            expires_at="2000-01-01T00:00:00+00:00",
        )
        self.store.record_knowledge(
            "engineering-note", "Stable engineering note", "engineering",
            "Reusable implementation decision",
        )
        self.assertEqual(self.store.search_knowledge("Temporary"), [])
        self.assertEqual(len(self.store.search_knowledge("engineering")), 1)
        self.assertEqual(self.store.prune_expired_knowledge(now="2026-12-18T00:00:00+00:00"), 1)
        self.assertEqual(len(self.store.search_knowledge("Temporary", include_expired=True)), 0)

    def test_knowledge_confidence_and_size_are_validated(self):
        with self.assertRaisesRegex(ValueError, "confidence"):
            self.store.record_knowledge("bad", "Bad", "research", "body", confidence=1.5)
        with self.assertRaisesRegex(ValueError, "content"):
            self.store.record_knowledge("bad", "Bad", "research", "x" * 200001)


if __name__ == "__main__":
    unittest.main()
