from datetime import datetime, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skynet_runtime import ideas, source_audit as audit


class Sources(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.t = int(self.now.timestamp())
        self.settings = SimpleNamespace(project_feed=True, extra_feeds=("wl","dev","contract"),
                                        telegram_allowed_user_ids={42})
        self.store = Mock()
        self.store.is_paused.return_value = False
        self.valid = dict(status="ok", success=self.t, signals=[], stats={"read":0,"fresh":0})

    def test_zero_requires_confirmed_empty_response(self):
        for reason, change in (
            ("blocked", {"blocked": True}),
            ("blocked", {"status":"blocked"}),
            ("waiting", {"status":None}),
            ("unavailable", {"status":"unavailable"}),
            ("format", {"status":"format"}),
            ("running", {"status":"running","due":self.t+1}),
            ("outdated", {"status":"running","due":self.t}),
            ("outdated", {"success":self.t-10800}),
            ("outdated", {"success":self.t+1}),
            ("incomplete", {"stats":{"fresh":0}}),
            ("incomplete", {"signals":[["id", self.t+5, []]]}),
            ("incomplete", {"stats":{"read":0,"fresh":True}}),
            ("empty", {"success":self.t-10799}),
            ("stale", {"stats":{"read":1,"fresh":0}}),
            ("excluded", {"stats":{"read":2,"fresh":1},"signals":[]}),
            ("expired", {"stats":{"read":2,"fresh":1},"signals":[["id",self.t,[]]]}),
            ("ready", {"stats":{"read":2,"fresh":1},"signals":[["id",self.t+1,[]]]}),
        ):
            with self.subTest(reason=reason):
                self.assertEqual(audit.classify(dict(self.valid, **change), self.t), reason)
        self.assertEqual(audit.classify({}, self.t), "waiting")

    def test_expired_then_recovered_and_no_reuse_of_failed_snapshot(self):
        rows = {"fl":dict(self.valid, stats={"read":1,"fresh":1},signals=[["id",self.t+30,[]]])}
        self.store.market_state.side_effect = lambda feed: rows.get(feed,{})
        from datetime import timedelta
        later = self.now + timedelta(seconds=30)
        report = ideas.evaluate(self.store,self.settings,later)
        self.assertEqual(report["project_health"]["fl"],"expired")
        self.assertEqual(report["project_flow"]["fl"],dict(excluded=0,expired=1,active=0))
        self.assertEqual(report["projects"],0)
        rows["fl"]["blocked"] = True
        self.assertEqual(ideas.evaluate(self.store,self.settings,later)["project_flow"],{})
        rows["fl"] = dict(self.valid, success=self.t+30, stats={"read":1,"fresh":1},
                          signals=[["id2",self.t+60,[]]])
        recovered = ideas.evaluate(self.store,self.settings,later)
        self.assertEqual(recovered["project_flow"]["fl"],dict(excluded=0,expired=0,active=1))
        self.assertEqual(recovered["projects"],1)
        self.assertEqual(ideas.evaluate(self.store,self.settings,later+timedelta(hours=3))["project_flow"],{})

    def test_two_snapshots_recover_without_counting_vacancies(self):
        rows = {"fl":dict(self.valid, blocked=True), "wl":self.valid,
                "dev":{"status":"unavailable","reason":"private message"},
                "contract":dict(self.valid, signals=[["job", self.t+300, []]])}
        self.store.market_state.side_effect = rows.get
        first = ideas.evaluate(self.store,self.settings,self.now)
        self.assertEqual(first["project_health"], {"fl":"blocked","wl":"empty","dev":"unavailable"})
        self.assertEqual((first["projects"], first["contracts"]), (0,1))
        report = ideas.panel(self.store,self.settings,self.now)
        self.assertIn("доступ остановлен", report)
        self.assertIn("записей нет", report)
        self.assertIn("не удалось прочитать", report)
        self.assertNotIn("private message",report)
        rows["dev"] = dict(self.valid,stats={"read":2,"fresh":2},
                           signals=[["id",self.t+300,[]]]*2)
        after = ideas.evaluate(self.store,self.settings,self.now)
        self.assertEqual(after["project_health"]["dev"], "ready")
        self.assertEqual(after["projects"],1)
        self.assertEqual(first["project_health"]["dev"],"unavailable")
        self.assertTrue(rows["fl"]["blocked"])
        self.store.update_market.assert_not_called()

    def test_local_failure_report_names_only_controlled_inputs(self):
        self.store.market_state.return_value = {}
        def broken(feed,case):
            if feed=="wl" and case=="expired":
                raise AssertionError("private exception")
        with patch("skynet_runtime.engineering.probe",side_effect=broken):
            result = audit.run(self.store,self.settings,42)
        self.assertIn("14/15",result)
        self.assertIn("wl/expired",result)
        self.assertNotIn("private exception",result)

    def test_disabled_owner_and_pause(self):
        self.settings.extra_feeds = ()
        self.settings.project_feed = False
        with patch("skynet_runtime.engineering.probe") as probe:
            self.assertIn("отключены", audit.run(self.store,self.settings,42))
            with self.assertRaises(PermissionError):
                audit.run(self.store,self.settings,7)
            self.store.is_paused.return_value = True
            with self.assertRaises(RuntimeError):
                audit.run(self.store,self.settings,42)
            probe.assert_not_called()
