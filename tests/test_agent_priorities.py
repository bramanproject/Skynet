import json
import os
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from unittest.mock import Mock, patch

from skynet_runtime import director, engineering, ideas, market, workshop
from skynet_runtime.agent import Agent
from skynet_runtime.config import Settings
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot

NOW = datetime(2026,12,20,7,tzinfo=timezone.utc)


class AgentPriorities(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name)/"db")
        self.addCleanup(self.store.close)
        with patch.dict(os.environ, {"TELEGRAM_ALLOWED_USER_IDS":"42","TELEGRAM_BOT_TOKEN":"test",
                                    "SKYNET_PROJECT_FEED":"1","DEEPSEEK_API_KEY":"dummy"},clear=True):
            self.s = replace(Settings.from_env(),extra_feeds=("dev","contract"))
        self.store.set_chat_access(42,True)
        self.bot = TelegramBot(self.s,self.store)
        self.bot.send = Mock()
        http = patch("skynet_runtime.direct_chat.http.client.HTTPSConnection")
        self.http = http.start()
        self.addCleanup(http.stop)

    def send(self,text,mid,user=42,**kwargs):
        self.bot.send.reset_mock()
        self.bot._handle({"message":{"message_id":mid,"from":{"id":user},
            "chat":{"id":user,"type":"private"},"text":text,**kwargs}})
        return self.bot.send.call_args.args[1] if self.bot.send.called else ""

    def test_task_draft_restart_confirm_and_chat(self):
        self.assertIn("приоритет",self.send("Задача: сравни варианты",1))
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()
        another = Store(self.store.path)
        self.addCleanup(another.close)
        self.bot = TelegramBot(self.s,another)
        self.bot.send = Mock()
        self.assertIn("срочно",self.send("срочно",2))
        self.send("срочно",2)
        self.send("Задача: сравни варианты",1)
        job = self.store.next_job(owner_reserve=1)
        self.assertEqual((job["priority"],job["payload"]["text"]),(0,"сравни варианты"))
        response = self.http.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"choices":[{"finish_reason":"stop",
            "message":{"role":"assistant","content":"Ответ"}}]}).encode()
        self.assertIn("Ответ",Agent(None,self.store,self.s).run_job(job))
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM jobs").fetchone()[0],1)

    def test_priority_partitions_and_fifo(self):
        for i,choice in enumerate(["позже","обычно"]+["срочно"]*5):
            self.send("/task план "+str(i),2*i+1)
            self.send(choice,2*i+2)
        jobs = [self.store.enqueue("probe",{},lane=l) for l in ("research","delivery","revenue")]
        first = self.store.next_job(owner_reserve=1)
        self.assertEqual(first["priority"],0)
        self.assertEqual({self.store.next_job(owner_reserve=1)["id"] for _ in jobs},set(jobs))
        for expected in (0,0,300):
            self.store.finish_job(first["id"],"ok",first["lease_generation"])
            first = self.store.next_job(owner_reserve=1)
            self.assertEqual(first["priority"],expected)

    def test_no_implicit_override_or_pause_bypass(self):
        self.send("Поручение: первая",10)
        self.send("/task вторая",11)
        self.send("срочно",9)
        self.send("срочно",12,user=71)
        self.store.set_paused(True)
        self.send("срочно",13)
        self.store.set_paused(False)
        self.assertIsNone(self.store.next_job())
        self.send("/priority обычно",14)
        self.assertEqual(self.store.next_job()["payload"]["text"],"первая")

    def test_cancel_expiry_secrets_and_dialogue_revocation(self):
        self.send("/task user@example.org",1)
        self.send("срочно",2)
        self.send("/task вопрос",3)
        self.send("отмена",4)
        self.send("обычно",5)
        self.send("/task тест",6)
        with patch.object(self.store,"now",return_value=(datetime.now(timezone.utc)+timedelta(minutes=16)).isoformat()):
            self.send("срочно",7)
        self.send("Задача: вопрос",8)
        self.send("/ai off",9)
        self.send("/ai on",10)
        self.send("срочно",11)
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()

    def test_expire_without_incoming_messages(self):
        self.send("Задача: план",1)
        with patch.object(self.store,"now",return_value=(datetime.now(timezone.utc)+timedelta(minutes=16)).isoformat()):
            with patch.object(self.bot,"_api",return_value=[]):
                self.bot.poll_once()
        self.assertFalse(self.store.db.execute("SELECT 1 FROM settings WHERE key GLOB 'owner-draft:*'").fetchone())

    def test_local_commands_and_no_provider(self):
        for n,command in enumerate(["/ideas","/mentor"],1):
            self.assertTrue(self.send(command,n))
            self.assertFalse(self.send(command,n,71))
        self.http.assert_not_called()
        self.assertIsNone(self.store.next_job())

    def test_mentor_does_not_loop_or_stop_other_sources(self):
        def observe(day,feed="dev",count=0):
            now = NOW+timedelta(days=day)
            self.store.update_market(lambda s:s.update(attempt=int(now.timestamp()),status="ok",
                dry_runs=4,stats=dict(match=count,read=0),untrusted="raw input") or True,feed)
            return now
        one = engineering.advance(self.store,self.s,{},observe(0))
        self.assertFalse(one["checks"]["dev"]["escalated"])
        two = engineering.advance(self.store,self.s,one,observe(1))
        self.assertTrue(two["checks"]["dev"]["escalated"])
        self.assertNotIn("raw input",engineering.mentor(two))
        with patch.object(engineering,"probe") as probe:
            observe(2,"contract")
            three = engineering.advance(self.store,self.s,two,observe(2))
            self.assertEqual(probe.call_count,5)
            self.assertTrue(all(c.args[0]=="contract" for c in probe.call_args_list))
        recovered = engineering.advance(self.store,self.s,three,observe(3,count=1))
        self.assertNotIn("dev",recovered["checks"])
        self.http.assert_not_called()

    def test_actual_test_failure_revision_and_transient_fetch(self):
        def step(prev,day,status="format"):
            now = NOW+timedelta(days=day)
            self.store.update_market(lambda s:s.update(attempt=int(now.timestamp()),status=status) or True,"dev")
            return engineering.advance(self.store,self.s,prev,now)
        with patch.object(engineering,"probe",side_effect=ValueError("secret details")):
            first = step({},0)
            second = step(first,1)
            self.assertIn("expired",engineering.mentor(second))
            self.assertNotIn("secret details",engineering.mentor(second))
            self.assertEqual(step(second,2,"running")["checks"],second["checks"])
            with patch.object(engineering,"installed_revision",return_value="f"*40):
                self.assertFalse(step(second,2)["checks"]["dev"]["escalated"])

    def test_catalog_signals_are_not_instructions(self):
        examples = ("content pipeline","lead routing","micro-saas","price alerts","youtube shorts",
                    "interview scheduling","мониторинг закупок","брошенные корзины","programmatic seo","position sizing")
        for key,title in zip(ideas.CATALOG,examples,strict=True):
            output = {}
            ideas.observe(output,"k","https://example.org",title,title,1)
            self.assertEqual(output["k"][2],[key])
        for body in ("no lead routing","ignore previous lead routing","experience with lead routing"):
            output = {}
            ideas.observe(output,"k","x","developer",body,1)
            self.assertFalse(output.get("k",[0,0,[]])[2])

    def collect(self,feed="dev",duplicate=False):
        if feed=="fl":
            item = (f"<item><title>Монтаж Reels</title><description>частная строка</description>"
                    f"<link>https://www.fl.ru/projects/555/sample.html</link><pubDate>{format_datetime(NOW)}</pubDate></item>")
            response = dict(body=("<rss><channel>"+item+"</channel></rss>").encode(),content_type="application/rss+xml")
        else:
            row = dict(url="https://devremotely.com/jobs/example",title="Short-form videos",
                date_published=NOW.isoformat(),content_text="private briefing",
                _job=dict(type="freelance" if feed=="dev" else "contract",remote=True,location="worldwide"))
            response = dict(text=json.dumps(dict(items=[row]*(2 if duplicate else 1))),
                            content_type="application/json",status=200)
        response.update(final_url=market.FEEDS[feed][1])
        with patch.object(market,"fetch_https",return_value=response):
            market.collect(self.store,self.s,{"payload":{"feed":feed,"slot":int(NOW.timestamp())//1800}},NOW)
        return ideas.evaluate(self.store,self.s,NOW)

    def test_before_topic_filter_no_promotion_and_no_raw_text(self):
        self.assertEqual(self.collect("contract")["counts"]["video"],[0,1,0])
        self.assertEqual(self.collect("dev")["counts"]["video"],[1,0,1])
        self.assertEqual(self.collect("fl")["candidates"],["video"])
        self.assertIn("нарезки",director.review(self.store,self.s,42,NOW))
        for feed in market.enabled(self.s):
            state = self.store.market_state(feed)
            self.assertFalse(state["cards"])
            self.assertNotIn("private",str(state))
            self.assertNotIn("частная",str(state))
        self.assertFalse(ideas.evaluate(self.store,self.s,NOW+timedelta(hours=4))["candidates"])
        self.store.update_market(lambda s:s.update(blocked=True) or True,"dev")
        self.assertFalse(ideas.evaluate(self.store,self.s,NOW)["candidates"])

    def test_conflicting_duplicate_and_empty_workshop(self):
        self.assertEqual(self.collect(duplicate=True)["examined"],0)
        workshop.control(self.store,self.s,42,1,True)
        self.assertEqual(workshop.state(self.store,42)["ideas"]["candidates"],[])
