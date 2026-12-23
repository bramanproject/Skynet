import hashlib
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from skynet_runtime.store import Store
from skynet_runtime.agent import Agent
from skynet_runtime.source_registry import configured_sources, schedule_evidence, collect_source

class SourceRegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/"skynet.sqlite3")
        self.now=datetime(2026,12,18,12,tzinfo=timezone.utc)
        self.settings=SimpleNamespace(fetch_allowed_hosts={"example.org","other.org"},
            evidence_sources=("https://example.org/a","https://example.org/b","https://example.org/c",
                              "https://other.org/d","https://blocked.org/"),daily_hour_utc=9)
    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()
    def response(self, text="<p>Public evidence</p><script>bad</script>", content_type="text/html", final="https://example.org/a"):
        return {"text":text,"content_type":content_type,"final_url":final,
                "raw_sha256":hashlib.sha256(text.encode()).hexdigest()}
    def test_no_model_schedule_and_daily_dedupe(self):
        ids=schedule_evidence(self.store,self.settings,self.now)
        self.assertEqual(len(ids),3)
        self.assertEqual(schedule_evidence(self.store,self.settings,self.now),ids)
        self.assertEqual(self.store.research_source_summary()["active"],4)
        self.assertEqual(self.store.status()["jobs"]["queued"],3)
    def test_collect_uses_no_model_and_stores_provenance(self):
        schedule_evidence(self.store,self.settings,self.now)
        model=Mock()
        agent=Agent(model,self.store,self.settings)
        with patch("skynet_runtime.source_registry.fetch_https",return_value=self.response()) as fetch:
            result=agent.run_job({"kind":"source_collect","payload":{"url":"https://example.org/a"}})
            self.assertIn("Модель не вызывалась",result)
            fetch.assert_called_once_with("https://example.org/a",{"example.org"},max_bytes=200000,timeout=15,max_redirects=2,public_source=True)
            agent.run_job({"kind":"source_collect","payload":{"url":"https://example.org/a"}})
            self.assertEqual(fetch.call_count,1)
        self.assertEqual(model.mock_calls,[])
        row=self.store.db.execute("SELECT * FROM research_sources WHERE url='https://example.org/a'").fetchone()
        self.assertEqual(row["evidence_text"],"Public evidence")
        self.assertEqual(row["raw_sha256"],self.response()["raw_sha256"])
        self.assertEqual(row["seen_count"],1)
    def test_reject_revoked_source_and_unlisted_source(self):
        schedule_evidence(self.store,self.settings,self.now)
        self.settings.evidence_sources=()
        schedule_evidence(self.store,self.settings,self.now)
        with patch("skynet_runtime.source_registry.fetch_https") as fetch:
            with self.assertRaises(ValueError):
                collect_source(self.store,self.settings,"https://example.org/a")
            fetch.assert_not_called()
    def test_domain_budget_is_persistent_and_atomic(self):
        schedule_evidence(self.store,self.settings,self.now)
        self.assertIsNotNone(self.store.reserve_source_fetch("https://example.org/a","example.org"))
        self.assertIsNotNone(self.store.reserve_source_fetch("https://example.org/b","example.org"))
        self.assertIsNone(self.store.reserve_source_fetch("https://example.org/c","example.org"))
    def test_bad_type_and_redirect_are_rejected(self):
        schedule_evidence(self.store,self.settings,self.now)
        with patch("skynet_runtime.source_registry.fetch_https",return_value=self.response(content_type="application/pdf")):
            with self.assertRaises(ValueError):
                collect_source(self.store,self.settings,"https://example.org/a")
        with patch("skynet_runtime.source_registry.fetch_https",return_value=self.response(final="https://other.org/d")):
            with self.assertRaises(ValueError):
                collect_source(self.store,self.settings,"https://example.org/b")
        self.assertEqual(self.store.research_source_summary()["collected"],0)
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM source_fetch_attempts WHERE status='failed'").fetchone()[0],2)
    def test_query_credentials_and_unapproved_host_rejected(self):
        self.settings.evidence_sources=("https://example.org/a?q=1","https://user:secret@example.org/","http://example.org/",
                                        "https://blocked.org/","https://EXAMPLE.ORG/a")
        self.assertEqual(configured_sources(self.settings),[("https://example.org/a","example.org")])
    def test_same_text_does_not_reset_change_timestamp(self):
        schedule_evidence(self.store,self.settings,self.now)
        with patch("skynet_runtime.source_registry.fetch_https",return_value=self.response()):
            with patch.object(self.store,"today",return_value="2026-12-17"),patch.object(self.store,"now",return_value="2026-12-17T12:00:00+00:00"):
                collect_source(self.store,self.settings,"https://example.org/a")
            with patch.object(self.store,"today",return_value="2026-12-18"),patch.object(self.store,"now",return_value="2026-12-18T12:00:00+00:00"):
                collect_source(self.store,self.settings,"https://example.org/a")
        row=self.store.db.execute("SELECT * FROM research_sources WHERE url='https://example.org/a'").fetchone()
        self.assertEqual(row["changed_at"],"2026-12-17T12:00:00+00:00")
        self.assertEqual(row["seen_count"],2)
