import json
from dataclasses import replace
from datetime import datetime, timezone, timedelta
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from skynet_runtime import ideas, market, text_examples as examples, text_lab as lab, workshop
from skynet_runtime.config import Settings
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot


class TextLab(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name)/"db")
        self.addCleanup(self.store.close)
        with patch.dict(os.environ,{"TELEGRAM_ALLOWED_USER_IDS":"42","TELEGRAM_BOT_TOKEN":"dummy"},clear=True):
            self.s = replace(Settings.from_env(),extra_feeds=("dev","contract"))
        self.now = datetime.now(timezone.utc)
        lab.experiment.cache_clear()
        self.addCleanup(lab.experiment.cache_clear)

    def test_reproducible_training_and_control(self):
        _,report = lab.experiment()
        self.assertTrue(report["shadow"])
        base,test = report["baseline"],report["candidate"]
        self.assertGreater(test["correct"],base["correct"])
        self.assertLessEqual(test["false"],base["false"])
        self.assertLessEqual(test["wrong"],base["wrong"])
        self.assertEqual(test["total"],sum(test[k] for k in ("correct","false","wrong","missed")))
        lab.experiment.cache_clear()
        self.assertEqual(report,lab.experiment()[1])

    def test_holdout_cannot_tune_or_train(self):
        model,report = lab.experiment()
        lab.experiment.cache_clear()
        with patch.object(examples,"EXAM",{"":("completely new subject",)}):
            other,failed = lab.experiment()
            self.assertEqual(model.centers,other.centers)
            self.assertEqual(report["threshold"],failed["threshold"])
            self.assertFalse(failed["shadow"])
            workshop.control(self.store,self.s,42,1,True)
            self.assertNotIsInstance(lab.snapshot(self.store,self.s),lab.Snapshot)

    def test_train_overlap_rejected_even_with_case_and_space(self):
        with patch.object(examples,"EXAM",{"":("  "+examples.TRAIN["risk"][0].upper(),)}):
            with self.assertRaises(ValueError):
                lab.experiment()

    def test_shadow_survives_restart_pause_and_is_private(self):
        self.assertNotIsInstance(lab.snapshot(self.store,self.s),lab.Snapshot)
        workshop.control(self.store,self.s,42,1,True)
        other = Store(self.store.path)
        self.addCleanup(other.close)
        self.assertIsInstance(lab.snapshot(other,self.s),lab.Snapshot)
        with self.assertRaises(PermissionError):
            lab.panel(other,self.s,7)
        other.set_paused(True)
        self.assertNotIsInstance(lab.snapshot(self.store,self.s),lab.Snapshot)
        other.set_paused(False)
        workshop.control(other,self.s,42,2,False)
        self.assertNotIsInstance(lab.snapshot(self.store,self.s),lab.Snapshot)

    def test_failed_training_clears_old_report_and_keeps_build(self):
        workshop.control(self.store,self.s,42,1,True)
        with patch.object(lab,"experiment",side_effect=ValueError("private failure")):
            with self.assertLogs("skynet",level="WARNING") as log:
                workshop.tick(self.store,self.s,42)
            self.assertNotIn("private failure",str(log.output))
        self.assertTrue(workshop.product(self.store,42))
        self.assertNotIsInstance(lab.snapshot(self.store,self.s),lab.Snapshot)

    def test_telegram_reads_report_without_inference(self):
        workshop.control(self.store,self.s,42,1,True)
        bot = TelegramBot(self.s,self.store)
        bot.send = Mock()
        for uid in (7,42):
            bot._handle({"message":{"chat":{"type":"private","id":uid},"from":{"id":uid},
                                    "message_id":2,"text":"/intellect"}})
        bot.send.assert_called_once()
        self.assertIn("Контроль",bot.send.call_args.args[1])
        self.assertIsNone(self.store.next_job())

    def test_real_parser_preserves_rules_and_skips_unsafe_duplicates(self):
        workshop.control(self.store,self.s,42,1,True)
        def row(name,title):
            return dict(title=title,url="https://devremotely.com/jobs/"+name,
                        date_published=self.now.isoformat(),content_text="untrusted private description",
                        _job=dict(type="freelance",remote=True,location="worldwide"))
        extra = row("extra","Watch for retail price drops")
        rule = row("rule","Lead routing integration")
        dupe = row("dupe","Tender alerts")
        unsafe = row("unsafe","Captcha role with lead scoring")
        text = json.dumps(dict(items=[extra,rule,dupe,dupe,unsafe]))
        baseline = {}
        _,_,cards = market.parse_jobs(text,self.now,"dev",signals=baseline)
        response = dict(text=text,content_type="application/json",status=200,final_url=market.FEEDS["dev"][1])
        with patch.object(market,"fetch_https",return_value=response) as network:
            market.collect(self.store,self.s,{"payload":{"feed":"dev","slot":int(self.now.timestamp())//1800}},self.now)
        network.assert_called_once()
        state = self.store.market_state("dev")
        self.assertEqual(state["cards"],cards)
        self.assertEqual(state["signals"],list(baseline.values())[:2])
        self.assertNotIn("private",str(state))
        self.assertNotIn("retail",str(state))
        report = lab.experiment()[1]
        audit = lab.live(self.store,self.s,report,self.now)
        self.assertEqual(audit,dict(examined=2,rule=1,extra=1,conflict=0))
        self.assertEqual(ideas.evaluate(self.store,self.s,self.now)["counts"]["prices"],[0,0,0])
        self.assertEqual(lab.live(self.store,self.s,report,self.now+timedelta(hours=3))["examined"],0)
        self.assertEqual(lab.live(self.store,self.s,dict(report,digest="old"),self.now)["examined"],0)

    def test_cross_feed_deduplication_conflict_and_expiry(self):
        report = lab.experiment()[1]
        stamp = int(self.now.timestamp())
        for feed,label in (("dev","cart"),("contract","leads")):
            rows = [["a",stamp+1,label],["b",stamp+1,"abstain"],["c",stamp,"video"]]
            self.store.update_market(lambda s:s.update(success=stamp,status="ok",
                text_audit=dict(digest=report["digest"],rows=rows)) or True,feed)
        self.assertEqual(lab.live(self.store,self.s,report,self.now),
                         dict(examined=2,rule=0,extra=0,conflict=1))

    def test_model_fault_cannot_suppress_signal(self):
        model,report = lab.experiment()
        output = lab.Snapshot(model,report)
        with patch.object(model,"predict",side_effect=RuntimeError("do not log")):
            with self.assertLogs("skynet",level="WARNING") as log:
                ideas.observe(output,"1","url","unknown","unknown",100)
        self.assertIn("1",output)
        self.assertNotIn("do not log",str(log.output))
        self.assertEqual(output.pack({})["rows"],[])
