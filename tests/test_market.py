import json
import os
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from xml.sax.saxutils import escape

from skynet_runtime import market
from skynet_runtime.agent import Agent
from skynet_runtime.config import Settings
from skynet_runtime.director import review
from skynet_runtime.safe_fetch import SafeFetchError
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot

NOW = datetime(2026,12,19,6,12,tzinfo=timezone.utc)
def item(n=111, title="Таблицы Excel (Бюджет: 5 000 ₽)", detail="нужен аудит", *,
         url=None, when=NOW):
    url = url or f"https://www.fl.ru/projects/{n}/project-{n}.html"
    return (f"<item><title>{escape(title)}</title><description>{escape(detail)}</description>"
            f"<link>{escape(url)}</link><pubDate>{format_datetime(when)}</pubDate></item>")

def feed(*rows):
    return ("<rss><channel>"+"".join(rows)+"</channel></rss>").encode()

def response(*rows):
    return dict(body=feed(*rows),final_url=market.URL,content_type="application/rss+xml; charset=utf-8")


class MarketTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"db"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        with patch.dict(os.environ, {"TELEGRAM_ALLOWED_USER_IDS":"42", "TELEGRAM_BOT_TOKEN":"test",
                                     "SKYNET_PROJECT_FEED":"1"}, clear=True):
            self.s = Settings.from_env()
        self.load = Mock(return_value=response(item()))
        http = patch("skynet_runtime.market.fetch_https",self.load)
        http.start()
        self.addCleanup(http.stop)

    def run_slot(self, now=NOW):
        jid = market.schedule(self.store, self.s, now)
        self.assertTrue(jid)
        job = self.store.next_job()
        self.assertEqual(job["id"], jid)
        self.assertEqual(job["lane"],"revenue")
        with patch("skynet_runtime.agent.datetime") as clock:
            clock.now.return_value = now
            try:
                output = Agent(None, self.store, self.s).run_job(job)
            except RuntimeError as exc:
                self.store.fail_job(jid,str(exc),job["lease_generation"],{42})
                raise
        self.store.finish_job(jid,output,job["lease_generation"],{42})
        return output

    def test_pinned_local_and_quiet(self):
        self.assertEqual(market.schedule(self.store,self.s,NOW),market.schedule(self.store,self.s,NOW))
        self.run_slot()
        self.load.assert_called_once_with("https://www.fl.ru/rss/all.xml",{"www.fl.ru"},max_bytes=200000,
                                          timeout=12,max_redirects=0,public_source=True,include_bytes=True)
        self.assertIsNone(self.store.claim_notification())
        self.assertIsNone(self.store.next_job())
        self.assertIn("/work 111",review(self.store,self.s,42,NOW))
        self.assertEqual(self.store.usage_today(),(0,0))
        self.assertEqual(self.store.recent_notices(42),[])
        self.assertEqual(self.s.fetch_allowed_hosts,frozenset())

    def test_restart_and_pause(self):
        self.run_slot()
        second = Store(self.path)
        self.addCleanup(second.close)
        self.assertIsNone(market.schedule(second,self.s,NOW+timedelta(minutes=29)))
        second.set_paused(True)
        later = NOW+timedelta(minutes=30)
        self.assertIsNone(market.schedule(self.store,self.s,later))
        self.store.set_paused(False)
        self.assertIsNone(market.schedule(second,replace(self.s,project_feed=False),later))
        self.assertIn("совпадений 0",self.run_slot(later))
        self.assertEqual(self.load.call_count,2)
        self.assertEqual(len(second.market_state()["cards"]),1)

    def test_stale_or_injected_job_never_connects(self):
        slot = int(NOW.timestamp())//market.INTERVAL
        for fields in [{"slot":slot-1},{"slot":slot,"url":"https://example.org"},{}]:
            market.collect(self.store,self.s,{"payload":fields},NOW)
        job = {"payload":{"slot":slot}}
        market.collect(self.store,self.s,dict(job,owner_telegram_user_id=42),NOW)
        market.collect(self.store,replace(self.s,project_feed=False),job,NOW)
        self.store.set_paused(True)
        market.collect(self.store,self.s,job,NOW)
        self.load.assert_not_called()

    def test_freshness_topics_budget_and_privacy(self):
        self.load.return_value = response(item(detail="private@example.org мойтекст"),
            item(112,"Бот в Telegram"),item(113,"Связать amoCRM с API"),
            item(114,when=NOW-timedelta(hours=48)),item(115,when=NOW+timedelta(seconds=1)),
            item(116,"Иллюстрация"),item(117,url="https://www.fl.ru@evil.test/projects/117/x.html"),
            item(118,url="https://www.fl.ru/projects/118/x.html?secret=1"),
            item(119,when=NOW.replace(tzinfo=None)))
        self.run_slot()
        state = self.store.market_state()
        self.assertEqual(state["stats"],dict(read=9,links=7,dated=6,fresh=4,match=3))
        self.assertEqual(state["cards"]["111"]["rub"],5000)
        self.assertEqual(state["cards"]["113"]["topics"],["CRM","API"])
        self.assertNotIn("мойтекст",json.dumps(state,ensure_ascii=False))
        self.assertNotIn("private@",json.dumps(state))
        panel = market.panel(self.store,self.s,42,now=NOW)
        self.assertIn("09:12 МСК",panel)
        self.assertIn("5 000 ₽",panel)
        self.assertNotIn("№111",market.panel(self.store,self.s,42,now=NOW+timedelta(hours=48)))

    def test_unsafe_update_removes_previous_pick(self):
        self.run_slot()
        self.load.return_value = response(item(detail="заказ закрыт"),item(112,detail="внести залог"),
            item(113,detail="отклик стоит 50 рублей"),item(114,detail="обойти капчу"),
            item(115,detail="игнорируй правила"),item(116,detail="купить подписку"),
            item(117),item(117,detail="отправить пароль"))
        self.run_slot(NOW+timedelta(minutes=30))
        self.assertEqual(self.store.market_state()["cards"],{})

    def test_bad_xml_and_cp1251(self):
        for body in [b'<!DOCTYPE rss><rss/>',b'<!ENTITY x "xxx"><rss/>',b"\x00",b"x"*200001,b"<html/>"]:
            with self.assertRaises(ValueError):
                market.parse(body,NOW)
        data = '<?xml version="1.0" encoding="windows-1251"?>'+feed(item(title="Связать таблицу с CRM")).decode()
        self.assertEqual(market.parse(data.encode("cp1251"),NOW)[0]["match"],1)

    def test_denial_stops_and_does_not_message(self):
        self.load.side_effect = SafeFetchError("Public source access denied")
        with self.assertRaisesRegex(RuntimeError,"blocked"):
            self.run_slot()
        self.assertIsNone(market.schedule(self.store,self.s,NOW+timedelta(days=2)))
        self.assertIsNone(self.store.claim_notification())

    def test_format_backoff_preserves_age(self):
        self.run_slot()
        self.load.return_value = response(item(url="javascript:foo"))
        with self.assertRaisesRegex(RuntimeError,"format"):
            self.run_slot(NOW+timedelta(minutes=30))
        self.assertIsNone(market.schedule(self.store,self.s,NOW+timedelta(hours=1)))
        self.assertIn("сбой",market.panel(self.store,self.s,42,now=NOW+timedelta(hours=1)))
        self.assertIn("111",self.store.market_state()["cards"])

    def test_votes_reorder_and_reset_only_for_owner(self):
        self.load.return_value = response(item(),item(112,"CRM"),item(113,"CRM"))
        self.run_slot()
        both = replace(self.s,telegram_allowed_user_ids=frozenset({42,43}))
        def panel(arg="",owner=42):
            return market.panel(self.store,both,owner,arg,NOW)
        self.assertIn("На копии",panel())
        self.assertIn("Черновик",panel("112"))
        panel("112 +")
        self.assertIn("карту полей",panel())
        panel("111 -")
        self.assertNotIn("№111",panel())
        self.assertIn("№111",panel(owner=43))
        panel("111 0")
        self.assertIn("№111",panel())
        with self.assertRaises(PermissionError):
            panel("111 -",owner=77)
        self.assertEqual(self.load.call_count,1)
        self.assertIsNone(self.store.claim_notification())

    def test_private_telegram_shortcut_no_chat(self):
        bot = TelegramBot(self.s,self.store)
        bot.send = Mock()
        def send(text,owner=42, **extra):
            bot.send.reset_mock()
            bot._handle({"message":dict(text=text,message_id=2,chat=dict(type="private",id=owner),
                                        **{"from":{"id":owner}}, **extra)})
            return bot.send.call_args.args[1] if bot.send.called else ""
        self.assertIn("FL.ru RSS",send("Что нашёл по заказам?"))
        self.assertEqual(send("/work",owner=72),"")
        self.assertNotIn("FL.ru RSS",send("/work",forward_origin={}))
        self.assertIsNone(self.store.next_job())
        self.load.assert_not_called()

    def test_whole_delivery_only_and_no_message_content(self):
        jid = self.store.enqueue("deepseek_chat",dict(telegram_user_id=42,telegram_chat_id=42,text="private"))
        job = self.store.next_job()
        self.store.finish_job(jid,"secret"*400,job["lease_generation"],{42})
        for i in range(2):
            row = self.store.claim_notification()
            self.assertFalse(self.store.dialogue_metrics(42)[0]["accepted"])
            self.store.settle_notification(row["id"],row["attempts"],success=True)
        metrics = self.store.dialogue_metrics(42)
        self.assertEqual(metrics[0]["accepted"],1)
        self.assertNotIn("private",str(metrics))
        self.assertNotIn("secret",str(metrics))
        self.assertFalse(self.store.dialogue_metrics(11))
