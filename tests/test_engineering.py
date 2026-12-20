import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from skynet_runtime import engineering as eng, market, release, workshop
from skynet_runtime.store import Store

NOW = datetime(2026,12,20,7,tzinfo=timezone.utc)
SHA = "a"*40


class Engineering(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name)/"db")
        self.addCleanup(self.store.close)
        self.s = SimpleNamespace(telegram_allowed_user_ids={42},extra_feeds=("dev","him","wwr"))
        env = patch.dict(os.environ,{"RAILWAY_GIT_COMMIT_SHA":SHA,"RAILWAY_GIT_BRANCH":release._BRANCH,
                                     "SKYNET_GITHUB_TOKEN":"dummy-private-value"})
        env.start()
        self.addCleanup(env.stop)
        mock = patch("skynet_runtime.release.http.client.HTTPSConnection")
        self.http = mock.start()
        self.addCleanup(mock.stop)
        self.conn = self.http.return_value
        self.res = self.conn.getresponse.return_value
        self.res.status = 200
        self.res.read.return_value = json.dumps({"ref":"refs/heads/"+release._BRANCH,
                                                "object":{"sha":SHA,"type":"commit"}}).encode()

    def test_hourly_read_only_even_after_restart(self):
        release.check_head(self.store,NOW)
        other = Store(self.store.path)
        self.addCleanup(other.close)
        release.check_head(other,NOW+timedelta(seconds=3599))
        self.conn.request.assert_called_once()
        self.assertEqual(self.conn.request.call_args.args,("GET","/repos/bramanproject/Skynet/git/ref/heads/"+release._BRANCH))
        self.assertIn("совпадает",release.ref_summary(other,NOW))
        self.assertNotIn("dummy-private-value",str(release._ref_state(other)))
        with patch.dict(os.environ,{"RAILWAY_GIT_COMMIT_SHA":"b"*40}):
            self.assertIn("отличается",release.ref_summary(other,NOW))
        self.assertIn("свежего",release.ref_summary(other,NOW+timedelta(hours=2)))
        release.check_head(other,NOW+timedelta(hours=1))
        self.assertEqual(self.conn.request.call_count,2)

    def test_no_network_on_pause_missing_key_or_wrong_branch(self):
        for env in ({"SKYNET_GITHUB_TOKEN":""},{"RAILWAY_GIT_BRANCH":"main"}):
            with patch.dict(os.environ,env):
                release.check_head(self.store,NOW)
        self.store.set_paused(True)
        release.check_head(self.store,NOW)
        self.http.assert_not_called()

    def test_no_redirect_no_stale_success_no_leak(self):
        release.check_head(self.store,NOW)
        self.res.status = 302
        later = NOW+timedelta(hours=1)
        release.check_head(self.store,later)
        self.assertIn("http-302",release.ref_summary(self.store,later))
        self.assertEqual(self.res.read.call_count,1)
        self.res.status = 200
        for i,data in enumerate((b"bad",b"x"*16385,self.res.read.return_value.replace(b"refs/heads",b"refs/tags"),
                                 self.res.read.return_value.replace(b"commit",b"tree")),2):
            self.res.read.return_value=data
            release.check_head(self.store,NOW+timedelta(hours=i))
            self.assertEqual(release._ref_state(self.store)["status"],"unverified")
        self.assertEqual(self.conn.request.call_count,6)

    def test_diagnostics_from_observed_failures(self):
        for feed,read,fresh in (("dev",0,0),("him",20,4),("wwr",25,0)):
            self.store.update_market(lambda s:s.update(status="ok",dry_runs=4,attempt=int(NOW.timestamp()),
                stats=dict(read=read,fresh=fresh,match=0),untrusted="import os") or True,feed)
        result = eng.advance(self.store,self.s,{},NOW)
        self.assertEqual([r["reason"] for r in result["checks"].values()],["empty","filtered","stale"])
        for entry in result["checks"].values():
            self.assertEqual(entry["failed"],[])
            self.assertNotIn("import os",entry["code"])
            compile(entry["code"],"generated.py","exec")
        with patch.object(eng,"probe") as probe:
            self.assertEqual(eng.advance(self.store,self.s,result,NOW+timedelta(minutes=5)),result)
            probe.assert_not_called()
        self.store.update_market(lambda s:s.update(dry_runs=0) or True,"dev")
        self.assertNotIn("dev",eng.advance(self.store,self.s,result,NOW)["checks"])
        self.http.assert_not_called()

    def test_isolates_reader_failure_and_owner(self):
        self.store.update_market(lambda s:s.update(status="format",attempt=int(NOW.timestamp())) or True,"him")
        with patch.object(eng,"probe",side_effect=[None,ValueError(),None,None,None]):
            result = eng.advance(self.store,self.s,{},NOW)
        self.assertIn("4/5",eng.summary(result))
        self.assertEqual(result["checks"]["him"]["failed"],["expired"])
        with self.assertRaises(PermissionError):
            eng.panel(self.store,self.s,17,True)
        for feed,case in (("evil",["fresh"]),("fl",["malicious"])):
            with self.assertRaises(ValueError):
                eng.source(feed,case)

    def test_all_readers_have_positive_and_negative_controls(self):
        for feed in market.FEEDS:
            for case in eng.CASES:
                with self.subTest(feed=feed,case=case):
                    eng.probe(feed,case)
        self.http.assert_not_called()

    def test_workshop_reuses_intact_build_and_repairs_corruption(self):
        workshop.control(self.store,self.s,42,1,True)
        with patch.object(workshop,"_render",wraps=workshop._render) as render:
            workshop.tick(self.store,self.s,42)
            render.assert_not_called()
            state=workshop.state(self.store,42)
            state["page"]="broken"
            with self.store.db:
                workshop._save(self.store,42,state)
            workshop.tick(self.store,self.s,42)
            render.assert_called_once()
        self.assertIsNotNone(workshop.product(self.store,42))

    def test_no_spreadsheet_preference(self):
        rows = {str(i):dict(topics=[topic],at=int(NOW.timestamp())-i,rub=0,in_title=True)
                for i,topic in enumerate(("API","CRM","Таблицы"))}
        self.assertEqual([k for k,_ in market.shortlist({"cards":rows},42,NOW)],["0","1","2"])
        self.assertEqual(market.integration_signal("sync leads to hubspot")," crm")
        for text in ("experience with webhooks","no webhook integration","build without webhooks","familiar with webhooks"):
            self.assertFalse(market.integration_signal(text))
