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
        for env in ({"SKYNET_GITHUB_TOKEN":""},{"RAILWAY_GIT_BRANCH":"dev"}, {"RAILWAY_GIT_BRANCH":""}):
            with patch.dict(os.environ,env):
                release.check_head(self.store,NOW)
        self.store.set_paused(True)
        release.check_head(self.store,NOW)
        self.http.assert_not_called()


    def test_main_reads_only_its_own_ref_even_after_rollback(self):
        release.check_head(self.store, NOW)
        with patch.dict(os.environ, RAILWAY_GIT_BRANCH="main"):
            self.assertNotIn(SHA[:12], release.ref_summary(self.store, NOW))
            self.res.read.return_value = json.dumps({"ref":"refs/heads/main",
                                                      "object":{"type":"commit","sha":"b"*40}}).encode()
            release.check_head(self.store, NOW)
            self.assertEqual(self.conn.request.call_args.args, ("GET", "/repos/bramanproject/Skynet/git/ref/heads/main"))
            self.assertIn("main", release.ref_summary(self.store, NOW))
            self.assertIn("b"*12, release.ref_summary(self.store, NOW))
            release.check_head(self.store, NOW + timedelta(seconds=3599))
        self.assertIn(SHA[:12], release.ref_summary(self.store, NOW))
        self.assertEqual(self.conn.request.call_count, 2)

    def test_main_never_accepts_legacy_response(self):
        with patch.dict(os.environ, RAILWAY_GIT_BRANCH="main"):
            release.check_head(self.store, NOW)
            self.assertEqual(release._ref_state(self.store)["status"], "unverified")
            self.assertNotIn(SHA[:12], release.ref_summary(self.store, NOW))

    def test_nonlegacy_runtime_cannot_write_via_old_transports(self):
        from skynet_runtime import director_pr as pr, owner_plan
        for branch in ("main", "dev", "work/other", ""):
            with self.subTest(branch=branch), patch.dict(os.environ, RAILWAY_GIT_BRANCH=branch):
                self.assertFalse(pr.write_allowed(self.store, 42))
                self.assertIn("отключён", release.access())
                with self.assertRaises(PermissionError):
                    release._commit(b"test", SHA)
                with self.assertRaises(ValueError):
                    owner_plan._commit(release._BRANCH, SHA, b"test")
                for path in (pr.ROOT+"/git/refs", "/graphql", pr.ROOT+"/pulls"):
                    with self.assertRaises(PermissionError):
                        pr.github("POST", path, {})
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

    def _settle_project(self, now, regions, kinds, *, accepted=0, legacy=False):
        from skynet_runtime import source_audit
        items = []
        for location in ["US"]*regions + [None]*kinds + ["Worldwide"]*accepted:
            items.append(dict(url=f"https://devremotely.com/jobs/sample-{len(items)}",
                              title="Design", date_published=now.isoformat(),
                              _job=dict(remote=True, type="freelance", location=location)
                              if location else {}))
        signals = {}
        stats, _, _ = market.parse_jobs(json.dumps(dict(items=items)), now, signals=signals)
        self.assertEqual(stats["fresh"], len(items))
        self.assertEqual(sum(stats.get("losses", {}).values()), regions+kinds)
        if legacy:
            stats.pop("losses", None)
        stamp = int(now.timestamp())

        def settle(state):
            state.update(status="ok", attempt=stamp, success=stamp, dry_runs=4,
                         stats=stats, signals=list(signals.values()))
            source_audit.record(state, stamp)
            return True

        self.store.update_market(settle, "dev")

    def _project_check(self, previous, now, regions, kinds, *, accepted=0, legacy=False, failed=False):
        from skynet_runtime import development, ideas
        self._settle_project(now, regions, kinds, accepted=accepted, legacy=legacy)
        result = eng.advance(self.store, self.s, json.loads(json.dumps(previous)), now)
        data = dict(engineering=result, ideas=ideas.evaluate(self.store, self.s, now),
                    text_lab={"candidate": dict(false=0, wrong=0, missed=0)})
        expected = ("observe", 0) if accepted else ("coverage", 1)
        self.assertEqual(development.select(data), ("reader", 1) if failed else expected)
        return result, development.mentor_signal(data)["coverage"]

    def test_different_majorities_do_not_escalate_same_loss_total(self):
        first, _ = self._project_check({}, NOW, 2, 1)
        day = NOW + timedelta(days=1)
        second, count = self._project_check(first, day, 1, 2)
        self.assertEqual(count, 0)
        third, count = self._project_check(second, day+timedelta(days=1), 0, 4)
        self.assertEqual(count, 1)
        self.assertIn("тип занятости или формат работы", eng.mentor(third))
        with patch.object(eng, "probe") as probe:
            reset, count = self._project_check(third, day+timedelta(days=1, hours=1), 3, 0)
            self.assertEqual(count, 0)
            self.assertFalse(reset["checks"]["dev"]["escalated"])
            probe.assert_not_called()
        confirmed, count = self._project_check(reset, day+timedelta(days=2), 2, 1)
        self.assertEqual(count, 1)
        self.assertIn("регион", eng.mentor(confirmed))
        self.http.assert_not_called()

    def test_unseen_ready_snapshot_breaks_daily_comparison(self):
        first, _ = self._project_check({}, NOW, 2, 1)
        # The collector settles a project between workshop runs.
        self._settle_project(NOW+timedelta(hours=1), 0, 0, accepted=1)
        second, count = self._project_check(first, NOW+timedelta(days=1), 2, 1)
        self.assertEqual(count, 0)
        third, count = self._project_check(second, NOW+timedelta(days=2), 2, 1)
        self.assertEqual(count, 1)
        now = NOW+timedelta(days=2, hours=2)

        def reserve(state):
            state.update(status="running", attempt=int(now.timestamp()))
            return True

        self.store.update_market(reserve, "dev")
        self.assertEqual(eng.advance(self.store, self.s, third, now)["checks"], third["checks"])
        self._settle_project(now+timedelta(hours=1), 0, 0, accepted=1)
        now += timedelta(hours=2)
        self.store.update_market(reserve, "dev")
        self.assertNotIn("dev", eng.advance(self.store, self.s, third, now)["checks"])

    def test_loss_change_preserves_repeated_reader_failures(self):
        from skynet_runtime import development
        probe = eng.probe

        def faulty(feed, case):
            if case == "fresh":
                raise ValueError
            probe(feed, case)

        with patch.object(eng, "probe", side_effect=faulty):
            first, _ = self._project_check({}, NOW, 2, 1, failed=True)
            self._settle_project(NOW+timedelta(hours=1), 0, 0, accepted=1)
            second, _ = self._project_check(first, NOW+timedelta(days=1), 1, 2, failed=True)
        self.assertTrue(second["checks"]["dev"]["escalated"])
        self.assertEqual(development.mentor_signal({"engineering":second})["reader"], 1)
        self.assertNotIn("Больше половины", eng.mentor(second))

    def test_unconfirmed_project_losses_do_not_request_mentor(self):
        for regions, kinds, options in [(1,1,{}), (2,1,{"legacy":True}), (2,0,{"accepted":1})]:
            with self.subTest(options=options):
                first, _ = self._project_check({}, NOW, regions, kinds, **options)
                _, count = self._project_check(first, NOW+timedelta(days=1), regions, kinds, **options)
                self.assertEqual(count, 0)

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
