from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock

from skynet_runtime import market, sales, learning
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot

NOW = datetime(2026,12,19,10,tzinfo=timezone.utc)
STAMP = int(NOW.timestamp())


def row(number,topic="CRM"):
    return dict(url=f"https://www.fl.ru/projects/{number}/job.html",at=STAMP,
                topics=[topic],rub=20000,in_title=True)


class SalesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"db"
        self.db = Store(self.path)
        self.addCleanup(self.db.close)
        self.s = SimpleNamespace(telegram_allowed_user_ids={42,43},telegram_ready=True,
            telegram_bot_token="test",project_feed=True,extra_feeds=("him","dev","contract"),funded_model_ready=False)

    def put(self,feed="fl",**changes):
        state = dict(status="ok",success=STAMP,cards={"12":row(12)},latest=["12"],blocked=False)
        state.update(changes)
        self.db.update_market(lambda d:d.update(state) or True,feed)

    def panel(self,owner=42,now=NOW):
        return sales.panel(self.db,self.s,owner,now=now)

    def test_learning_promotes_only_checked_drafts_then_reverts(self):
        # Artificial feedback: price in the card is predictive. No real leads.
        examples = {str(i):[STAMP-50+i, ["CRM","fl",i%2,1],1 if i%2 else -1,str(i)]
                    for i in range(24)}
        cards = {"12":row(12), "13":row(13), "14":row(14)}
        cards["12"].update(rub=0,at=STAMP)
        cards["13"].update(in_title=False)
        cards["14"].update(in_title=False)
        self.put(cards=cards,latest=list(cards),examples={"42":examples})
        def choices(owner):
            return [n for n,_ in sales.candidates(self.db,self.s,owner,NOW)]
        initial = choices(42)
        self.assertEqual(initial,["12","13","14"])
        with patch("socket.socket",side_effect=AssertionError):
            learning.update(self.db,self.s,NOW)
            sales.update(self.db,self.s,NOW)
        self.assertEqual(choices(42),["13","14","12"])
        self.assertEqual(choices(43),initial)
        offer = self.db.sales_snapshot(42)["offers"][0]
        self.assertEqual(offer["number"],"13")
        self.assertIn("Linevia",offer["draft"])
        self.assertNotIn("skynet",offer["draft"].lower())
        self.put(cards=cards,latest=list(cards),votes={"42":{"12":["CRM",1]}})
        self.assertEqual(choices(42)[0],"12")
        self.put(cards=cards,latest=list(cards),votes={},examples={})
        self.assertEqual(choices(42),initial)
        self.assertIsNone(self.db.next_job())

    def test_learning_never_changes_membership_or_contract_priority(self):
        from skynet_runtime.skill_lab import sales_order, fingerprint
        history = [[i,["CRM","fl",i%2,1],1 if i%2 else -1] for i in range(24)]
        states = {"fl":{"latest":["1"],"examples":{"42":{
            str(i):r+[str(i)] for i,r in enumerate(history)}}},"him":{"latest":["h2"]}}
        report = dict(digest=fingerprint(history),result=dict(ready=True,better=True))
        snapshot = {"preferences":{"42":report}}
        selected = [("1",dict(row(1),rub=0)),("h2",row(2))]
        self.assertEqual(sales_order(snapshot,states,42,selected),selected)
        report["result"]["better"] = False
        self.assertIs(sales_order(snapshot,states,42,selected),selected)

    def test_idle_service_samples_without_inference(self):
        with patch("socket.socket",side_effect=AssertionError):
            self.assertEqual(sales.update(self.db,self.s,NOW),2)
            self.assertEqual(sales.update(self.db,self.s,NOW),0)
        self.assertIn("4 из 4",self.panel())
        self.assertIn("Расхождение 10",sales.panel(self.db,self.s,42,"demo",NOW))
        self.assertNotIn("Черновик",self.panel())
        self.assertIsNone(self.db.next_job())
        self.assertIsNone(self.db.claim_notification())
        self.assertEqual(self.db.usage_today(),(0,0))
        self.assertEqual(self.db.financial_summary("RUB")["confirmed_inflows_minor"],0)

    def test_snapshot_is_private_and_idempotent(self):
        self.put()
        sales.update(self.db,self.s,NOW)
        later = Store(self.path)
        self.addCleanup(later.close)
        with patch.object(sales,"prepare",side_effect=AssertionError):
            self.assertEqual(sales.update(later,self.s,NOW),0)
        self.assertIn("Черновик",self.panel())
        self.assertNotIn("https:",str(later.sales_snapshot(42)))
        self.assertFalse(later.save_sales(42,{},{}))
        with self.assertRaises(PermissionError):
            self.panel(9)
        market.panel(self.db,self.s,42,"12 -",NOW)
        self.assertNotIn("Черновик",self.panel())
        self.assertIn("Черновик",self.panel(43))

    def test_stale_cards_never_shown(self):
        self.put()
        sales.update(self.db,self.s,NOW)
        self.assertIn("Черновик",self.panel(now=NOW+timedelta(minutes=59)))
        self.assertNotIn("Черновик",self.panel(now=NOW+timedelta(hours=1)))
        for change in (dict(blocked=True),dict(status="running"),dict(latest=[]),
                       dict(cards={"12":row(12,"API")}),dict(status="format")):
            self.put(**change)
            self.assertNotIn("Черновик",self.panel())

    def test_project_rank_limit_and_dedup(self):
        self.put(cards={"12":row(12,"API")})
        self.put("him",cards={"h7":row(7,"Таблицы"),"h8":row(8),"h9":row(9)},latest=["h7","h8","h9"])
        self.put("contract",cards={"c7":row(7,"Таблицы")},latest=["c7"])
        sales.update(self.db,self.s,NOW)
        offers = self.db.sales_snapshot(42)["offers"]
        self.assertEqual(len(offers),3)
        self.assertEqual(offers[0]["number"],"12")
        self.assertIn("Hello!",offers[1]["draft"])
        self.assertEqual(sum(r["number"].endswith("7") for r in offers),1)
        self.assertIn("Контрактная вакансия",self.panel())

    def test_sample_failure_blocks_affected_offer(self):
        self.put(cards={"12":row(12),"13":row(13,"API")},latest=["12","13"])
        with patch("pilots.crm_audit.audit",return_value="wrong"):
            sales.update(self.db,self.s,NOW)
        self.assertNotIn("/sales 12",self.panel())
        self.assertIn("/sales 13",self.panel())

    def test_retry_after_restart_restores_only_live_offers(self):
        self.put(cards={"12":row(12),"13":row(13,"API")},latest=["12","13"])
        with patch("pilots.crm_audit.audit",return_value="wrong"):
            sales.update(self.db,self.s,NOW)
        self.assertIn("Проверка примера не прошла · CRM", self.panel())
        self.put(cards={"14":row(14),"13":row(13,"API")},latest=["14","13"])
        later = Store(self.path)
        self.addCleanup(later.close)
        self.s.telegram_allowed_user_ids = {42}
        with patch.object(sales,"sample",wraps=sales.sample) as check, patch("socket.socket",side_effect=AssertionError):
            self.assertEqual(sales.update(later,self.s,NOW+timedelta(seconds=299)),0)
            check.assert_not_called()
            now = NOW+timedelta(minutes=5)
            self.assertEqual(sales.update(later,self.s,now),1)
            self.assertEqual(sales.update(later,self.s,now),0)
            check.assert_called_once_with("CRM")
        self.assertNotIn("retries", later.sales_snapshot(42))
        panel = self.panel(now=now)
        self.assertIn("/sales 14",panel)
        self.assertIn("/sales 13",panel)
        self.assertNotIn("/sales 12",panel)
        self.assertIsNone(later.claim_notification())
        self.assertIsNone(later.next_job())

    def test_persistent_failure_backoff_pause_and_day_rollover(self):
        self.s.telegram_allowed_user_ids = {42}
        now = NOW
        with patch("pilots.crm_audit.audit",side_effect=ValueError("private")) as check:
            for minutes in (5,10,20,40,60,60):
                self.assertEqual(sales.update(self.db,self.s,now),1)
                state = self.db.sales_snapshot(42)
                self.assertNotIn("private",str(state))
                now += timedelta(minutes=minutes)
                self.assertEqual(state["retries"]["CRM"],[int(now.timestamp()),minutes*60])
                self.assertEqual(sales.update(self.db,self.s,now-timedelta(seconds=1)),0)
            self.db.set_paused(True)
            self.assertEqual(sales.update(self.db,self.s,now),0)
            self.assertEqual(check.call_count,6)
            self.db.set_paused(False)
            sales.update(self.db,self.s,NOW.replace(hour=23,minute=59))
        sales.update(self.db,self.s,NOW.replace(hour=0)+timedelta(days=1))
        self.assertEqual(len(self.db.sales_snapshot(42)["samples"]),4)
        self.assertNotIn("retries",self.db.sales_snapshot(42))

    def test_pause_no_write_and_new_day(self):
        self.db.set_paused(True)
        self.assertEqual(sales.update(self.db,self.s,NOW),0)
        self.assertFalse(self.db.save_sales(42,{},{"attempt":1}))
        self.db.set_paused(False)
        sales.update(self.db,self.s,NOW)
        tomorrow = NOW+timedelta(days=1)
        self.assertNotIn("4 из 4",self.panel(now=tomorrow))
        self.assertEqual(sales.update(self.db,self.s,tomorrow),2)

    def test_dry_runs_are_distinct_successes(self):
        response = dict(final_url=market.URL,body=b"<rss><channel/></rss>",content_type="text/xml")
        with patch.object(market,"fetch_https",return_value=response):
            for i in range(3):
                now = NOW+timedelta(minutes=30*i)
                job = {"payload":{"feed":"fl","slot":int(now.timestamp())//market.INTERVAL}}
                market.collect(self.db,self.s,job,now)
                market.collect(self.db,self.s,job,now)
            self.assertEqual(self.db.market_state()["dry_runs"],3)
            now += timedelta(minutes=30)
            response["body"] = b"""<rss><channel><item><title>CRM</title><link>https://www.fl.ru/projects/12/job.html</link>
                <pubDate>Sat, 19 Dec 2026 11:00:00 GMT</pubDate></item></channel></rss>"""
            job["payload"]["slot"] = int(now.timestamp())//market.INTERVAL
            market.collect(self.db,self.s,job,now)
        self.assertEqual(self.db.market_state()["dry_runs"],0)
        sales.update(self.db,self.s,now)
        self.assertIn("/sales 12",self.panel(now=now))

    def test_gap_requires_two_domains(self):
        for feed in ("dev","contract"):
            self.put(feed,cards={},latest=[],dry_runs=3)
        learning.update(self.db,self.s,NOW)
        self.assertFalse(self.db.list_capability_proposals())
        self.put("him",cards={},latest=[],dry_runs=3)
        learning.update(self.db,self.s,NOW)
        learning.update(self.db,self.s,NOW)
        self.assertEqual(len(self.db.list_capability_proposals()),1)
        self.assertEqual(self.db.list_capability_proposals()[0]["capability_id"],"market-coverage")

    def test_owner_alias_no_chat(self):
        bot = TelegramBot(self.s,self.db)
        bot.send = Mock()
        bot._handle({"message":{"text":"Что с продажами?","message_id":1,
            "chat":{"id":42,"type":"private"},"from":{"id":42}}})
        self.assertIn(sales.GOAL,bot.send.call_args.args[1])
        self.assertIsNone(self.db.next_job())
