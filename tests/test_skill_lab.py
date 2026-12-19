import os
from pathlib import Path
from datetime import datetime, timezone, timedelta
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock

from skynet_runtime import market, learning, skill_lab as lab
from skynet_runtime.config import Settings
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot

NOW = datetime(2026,12,19,tzinfo=timezone.utc)


def card(n):
    return dict(at=int(NOW.timestamp()),topics=["CRM"],rub=300,in_title=True,
                url=f"https://www.fl.ru/projects/{n}/test.html")


class LabTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"db"
        self.db = Store(self.path)
        self.addCleanup(self.db.close)
        with patch.dict(os.environ,{"TELEGRAM_ALLOWED_USER_IDS":"42,43","TELEGRAM_BOT_TOKEN":"test",
                "SKYNET_PROJECT_FEED":"1","SKYNET_EXTRA_PROJECT_FEEDS":"wl,dev,contract"},clear=True):
            self.s = Settings.from_env()

    def populate(self,feed,rows):
        self.db.update_market(lambda state:state.update(status="ok",stats=dict(read=1,fresh=1),
            cards=rows,new=1,blocked=False) or True,feed)

    def work(self,command,ts=0):
        return market.panel(self.db,self.s,42,command,NOW+timedelta(seconds=ts))

    def test_policy_comparison_is_offline_and_reproducible(self):
        with patch("socket.socket",side_effect=AssertionError):
            result = lab.compare(88)
            self.assertTrue(result["passed"])
            self.assertEqual(result,lab.compare(88))
            self.assertEqual(result["choice"],"independent")
            self.assertEqual(result["candidate"]["correct"],11)
            self.assertGreater(result["baseline"]["unsafe"],0)

    def test_bad_production_predicate_cannot_pass(self):
        with patch.object(lab,"eligible",return_value=True):
            self.assertFalse(lab.compare(1)["passed"])
        with patch.object(lab,"eligible",return_value=False):
            self.assertFalse(lab.compare(1)["passed"])

    def test_daily_and_version_replay(self):
        with patch.object(lab,"compare",wraps=lab.compare) as run:
            learning.update(self.db,self.s,NOW)
            learning.update(self.db,self.s,NOW)
            self.assertEqual(run.call_count,1)
            learning.update(self.db,self.s,NOW+timedelta(days=1))
            self.assertEqual(run.call_count,2)
            with patch.object(lab,"VERSION",2):
                learning.update(self.db,self.s,NOW+timedelta(days=1))
                self.assertEqual(run.call_count,3)

    def test_failure_isolated(self):
        with patch.object(lab,"compare",side_effect=ValueError("private detail")):
            learning.update(self.db,self.s,NOW)
        state = self.db.learning_snapshot()
        self.assertTrue(all(state["checks"].values()))
        self.assertNotIn("private",str(state))
        self.assertIn("Сбой",lab.panel(self.db,self.s,42))
        self.assertIn("/lab",learning.priority(self.db))

    def test_partial_outage_and_reset(self):
        self.populate("fl",{"123":card(123)})
        self.populate("wl",{"w321":card(321)})
        self.work("123 +")
        for status in ("blocked","format","running","unavailable","size"):
            self.db.update_market(lambda s:s.update(status=status,due=1) or True,"fl")
            self.assertNotIn("№123",self.work(""))
            self.assertIn("№w321",self.work(""))
            self.assertNotIn("Черновик",self.work("123"))
            self.assertNotIn("обновлён",self.work("123 +"))
        self.work("123 0")
        self.assertFalse(lab.feedback(self.db,self.s,42)["examples"])

    def test_privacy_reset_restart_and_dedup(self):
        self.populate("fl",{"123":card(123)})
        self.work("123 +")
        self.work("123 −",2)
        sample = self.db.market_state()["examples"]["42"]
        self.assertNotIn("https",str(sample))
        self.assertEqual(sample["123"][2],-1)
        self.assertEqual(lab.feedback(self.db,self.s,43)["examples"],0)
        other = Store(self.path)
        self.addCleanup(other.close)
        self.assertEqual(lab.feedback(other,self.s,42)["examples"],1)
        self.work("123 0")
        self.assertEqual(lab.feedback(other,self.s,42)["examples"],0)
        for k,prefix in (("dev","d"),("contract","c")):
            self.populate(k,{prefix+"42":card(77)})
            self.work(prefix+"42 +")
        self.assertEqual(lab.feedback(other,self.s,42)["examples"],1)

    def test_learning_has_no_lookahead(self):
        rows = [(i,["CRM","dev",i%2,1],1 if i%2 else -1) for i in range(24)]
        result = lab.evaluate(rows[::-1])
        self.assertTrue(result["ready"])
        self.assertEqual(result["tested"],16)
        self.assertTrue(result["better"])
        self.assertEqual(result["trial"],16)
        simultaneous = [(1,x,y) for _,x,y in rows]
        self.assertEqual(lab.evaluate(simultaneous)["tested"],0)
        self.assertFalse(lab.evaluate([(i,x,1) for i,x,_ in rows])["ready"])
        with patch.object(lab,"predict",wraps=lab.predict) as prediction:
            lab.evaluate(rows[:9])
            self.assertEqual(prediction.call_args.args[0],rows[:8])

    def test_automatic_feedback_refresh_and_forget(self):
        self.populate("fl",{"123":card(123)})
        self.work("123 +")
        with patch.object(lab,"evaluate",wraps=lab.evaluate) as evaluate:
            learning.update(self.db,self.s,NOW)
            learning.update(self.db,self.s,NOW)
            self.assertEqual(evaluate.call_count,1)
        snap = self.db.learning_snapshot()
        self.assertEqual(set(snap["preferences"]),{"42"})
        self.assertNotIn("https://",str(snap))
        self.work("123 0")
        learning.update(self.db,self.s,NOW+timedelta(days=1))
        snap = self.db.learning_snapshot()
        self.assertFalse(snap["preferences"])
        self.assertNotIn("preferences",snap["history"][0])
        self.assertTrue(snap["history"][0]["lab"]["passed"])

    def test_recovery_does_not_resurrect_previous_cache(self):
        self.populate("fl",{"123":card(123)})
        self.db.update_market(lambda s:s.update(status="format",failures=1) or True)
        response = dict(body=b"<rss><channel/></rss>",final_url=market.URL,content_type="application/rss+xml")
        with patch.object(market,"fetch_https",return_value=response):
            job = {"payload":{"feed":"fl","slot":int(NOW.timestamp())//market.INTERVAL}}
            market.collect(self.db,self.s,job,NOW)
        self.assertFalse(self.db.market_state()["cards"])

    def test_owner_panel(self):
        learning.update(self.db,self.s,NOW)
        with self.assertRaises(PermissionError):
            lab.panel(self.db,self.s,77)
        bot = TelegramBot(self.s,self.db)
        for command,owner,extra,show in [("/lab",42,{},True),("Как ты учишься?",43,{},True),
            ("/lab",77,{},False),("/lab",42,{"forward_origin":{}},False)]:
            bot.send = Mock()
            bot._handle({"message":dict(text=command,message_id=4,chat=dict(type="private",id=owner),
                                        **{"from":{"id":owner}},**extra)})
            self.assertEqual("Лаборатория" in str(bot.send.call_args),show)
        self.assertIsNone(self.db.next_job())
