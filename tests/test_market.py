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

    def test_audit_tracks_only_completed_attempts_and_recovers(self):
        from skynet_runtime import ideas
        self.load.side_effect = [OSError(), response(), response(), response(item())]
        with self.assertRaises(RuntimeError):
            self.run_slot()
        second = Store(self.path)
        self.addCleanup(second.close)
        for _ in range(3):
            report = ideas.panel(second, self.s, NOW)
            self.assertIn("не удалось прочитать", report)
            self.assertNotIn("две проверки", report)
        self.assertEqual(len(second.market_state()["project_checks"]), 1)
        for minutes, text in ((60,"чтение восстановлено"),(90,"две проверки подряд"),
                              (120,"есть проекты для анализа")):
            stamp = NOW + timedelta(minutes=minutes)
            self.run_slot(stamp)
            self.assertIn(text, ideas.panel(second, self.s, stamp))
            self.assertEqual(len(second.market_state()["project_checks"]), 2)
        self.assertEqual(self.load.call_count, 4)
        self.assertIsNone(self.store.claim_notification())
        self.assertIsNone(self.store.next_job())

    def test_mentor_forgets_drought_after_intermediate_recovery_and_restart(self):
        from skynet_runtime import development, engineering, ideas, workshop

        def read(now, *rows):
            self.load.return_value = response(*rows)
            self.run_slot(now)

        def review(now, expected):
            before = workshop.state(self.store, 42).get("engineering", {})
            checks = engineering.advance(self.store, self.s, before, now)
            data = dict(engineering=checks, ideas=ideas.evaluate(self.store, self.s, now),
                        text_lab={"candidate": dict(false=0, wrong=0, missed=0)})
            self.assertEqual(development.select(data), ("coverage", 1))
            self.assertEqual(development.mentor_signal(data)["coverage"], expected)
            with self.store.db:
                workshop._save(self.store, 42, data)

        for minutes in (0, 30, 60):
            read(NOW + timedelta(minutes=minutes))
        review(NOW + timedelta(hours=1), 0)
        day = NOW + timedelta(days=1)
        read(day)
        review(day, 1)

        # A project outside the sales topics restores coverage without a sales match.
        recovery = day + timedelta(minutes=30)
        read(recovery, item(title="Design", when=recovery))
        self.assertEqual(ideas.evaluate(self.store, self.s, recovery)["projects"], 1)
        self.assertEqual(self.store.market_state()["stats"]["match"], 0)
        for minutes in (60, 90, 120):
            read(day + timedelta(minutes=minutes))
        self.store.close()
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        self.assertEqual([x[1] for x in self.store.market_state()["project_checks"]], ["empty"]*2)
        with patch.object(engineering, "probe") as probe:
            review(day + timedelta(hours=2), 0)
            review(day + timedelta(hours=2, minutes=1), 0)
            probe.assert_not_called()
        tomorrow = day + timedelta(days=1)
        read(tomorrow)
        review(tomorrow, 1)

    def test_snapshot_age_is_not_a_filter_or_a_second_attempt(self):
        from skynet_runtime import ideas
        # All three items meet the age condition when fetched. One is unsafe.
        old = NOW - timedelta(hours=48) + timedelta(seconds=30)
        self.load.return_value = response(item(111,when=old), item(112,detail="captcha"), item(113))
        self.run_slot()
        initial = self.store.market_state()
        for delay, expected in ((0,(1,0,2)),(29,(1,0,2)),(30,(1,1,1))):
            now = NOW + timedelta(seconds=delay)
            data = ideas.evaluate(self.store,self.s,now)
            counts = data["project_flow"]["fl"]
            self.assertEqual((counts["excluded"],counts["expired"],counts["active"]),expected)
            self.assertEqual(sum(counts.values()),3)
        report = ideas.panel(self.store,self.s,now)
        self.assertIn("истёк срок 1",report)
        self.assertNotIn("captcha",report)
        self.assertEqual(self.store.market_state(),initial)
        self.load.assert_called_once()

    def test_fresh_loss_reasons_reconcile_and_clear_on_new_snapshot(self):
        from skynet_runtime import ideas
        old = item(115,when=NOW-timedelta(days=4))
        self.load.side_effect = [response(item(),item(),item(),item(112,title=""),
            item(113,detail="captcha"),item(114),old,old),response(item(114))]
        self.run_slot()
        data = ideas.evaluate(self.store,self.s,NOW)
        self.assertEqual(data["project_losses"]["fl"],dict(duplicate=1,fields=1,policy=1))
        self.assertEqual(sum(data["project_losses"]["fl"].values())+data["projects"],4)
        report = ideas.panel(self.store,self.s,NOW)
        self.assertIn("дубли 1",report)
        self.assertNotIn("captcha",report)
        later = NOW+timedelta(minutes=31)
        self.run_slot(later)
        self.assertNotIn("дубли",ideas.panel(self.store,self.s,later))
        self.assertEqual(ideas.evaluate(self.store,self.s,later)["project_losses"],{})

    def test_loss_summary_requires_complete_known_counters(self):
        from skynet_runtime.source_audit import validated_losses
        for counts in ({"arbitrary":1},{"fields":True},{"kind":2},{"fields":-1,"kind":2},None):
            self.assertEqual(validated_losses({"losses":counts},1),{})
        self.assertEqual(validated_losses({},1),{})

    def test_json_losses_distinct_from_topic_and_age(self):
        from skynet_runtime import ideas
        self.s = replace(self.s,project_feed=False,extra_feeds=("dev",))
        def row(key, **changes):
            entry = dict(url="https://devremotely.com/jobs/"+key,title="Design",
                         date_published=NOW.isoformat(),
                         _job=dict(remote=True,type="freelance",location="Worldwide"))
            return dict(entry,**changes)
        items = [row("dup"),row("dup"),row("field",title=""),row("ok"),
                 row("bad",content_text="captcha"),row("other",_job={}),
                 row("local",_job=dict(remote=True,type="freelance",location="US"))]
        for minutes, batch in ((0,items),(31,[row("ok")])):
            now = NOW+timedelta(minutes=minutes)
            self.load.return_value = dict(content_type="application/json",status=200,
                final_url=market.FEEDS["dev"][1],text=json.dumps({"items":batch}))
            market.schedule(self.store,self.s,now,"dev")
            job = self.store.next_job()
            result = market.collect(self.store,self.s,job,now)
            self.store.finish_job(job["id"],result,job["lease_generation"])
            data = ideas.evaluate(self.store,self.s,now)
            expected = {} if minutes else {"dev":dict(duplicate=1,fields=1,policy=1,kind=1,region=1)}
            self.assertEqual(data["project_losses"],expected)
            self.assertEqual(data["projects"],1)
            self.assertEqual(sum(data["project_losses"].get("dev",{}).values())+1,data["project_fresh"])

    def test_repeated_causes_need_distinct_reads_and_survive_restart(self):
        from skynet_runtime import ideas
        dup = response(item(),item())
        rejected = response(item(detail="captcha"))
        self.load.side_effect = [dup,rejected,rejected,response(item()),rejected]
        self.run_slot()
        second = Store(self.path)
        self.addCleanup(second.close)
        for i in range(5):
            now = NOW+timedelta(minutes=31*i)
            if i:
                self.run_slot(now)
            for _ in range(2):
                report = ideas.panel(second,self.s,now)
                self.assertEqual("Повторная причина" in report,i==2)
                if i==1:
                    self.assertIn("причины изменились",report)
                if i==2:
                    self.assertIn("Повторная причина — ограничения содержания",report)
                if i==3:
                    self.assertNotIn("ограничения содержания",report)
        self.assertEqual(self.load.call_count,5)

    def test_interrupted_read_breaks_repetition_with_partial_losses(self):
        from skynet_runtime import ideas
        mixed = response(item(),item(),item(112))
        self.load.side_effect = [mixed,OSError(),mixed,mixed]
        self.run_slot()
        with self.assertRaises(RuntimeError):
            self.run_slot(NOW+timedelta(minutes=31))
        for minutes in (92,123):
            now = NOW+timedelta(minutes=minutes)
            self.run_slot(now)
            report = ideas.panel(self.store,self.s,now)
            self.assertEqual("Повторная причина — дубли" in report,minutes==123)

    def test_loss_share_uses_distinct_fresh_ids_across_restart(self):
        from skynet_runtime import ideas, source_audit
        bad = item(detail="captcha")
        old = item(777, when=NOW-timedelta(days=4))
        self.load.side_effect = [
            response(bad, old, *(item(n) for n in range(120,139))),
            response(bad, old), response(bad, item(112, detail="captcha"), item(113)),
            response(bad, item(112)), response(item())]
        self.run_slot()
        reader = Store(self.path)
        self.addCleanup(reader.close)
        for i, expected in enumerate(("1/20 → 1/1", "1/1 → 2/3", "2/3 → 1/2", ""), 1):
            now = NOW + timedelta(minutes=31*i)
            self.run_slot(now)
            snapshot = reader.market_state()
            for _ in range(2):
                report = source_audit.run(reader, self.s, 42, now=now)
                if expected:
                    self.assertIn("ограничения содержания " + expected, report)
                else:
                    self.assertNotIn("→", report)
                self.assertEqual("больше половины в обеих проверках" in report, i == 2)
                self.assertNotIn("captcha", report)
            self.assertEqual(reader.market_state(), snapshot)
            self.assertEqual(len(snapshot["loss_checks"]), 2)
            self.assertEqual(ideas.evaluate(reader, self.s, now)["projects"], (0,1,1,1)[i-1])
        self.assertEqual(self.load.call_count, 5)

    def test_legacy_or_unverified_loss_totals_do_not_imply_shares(self):
        from skynet_runtime import source_audit
        self.load.return_value = response(item(),item())
        self.run_slot()
        self.run_slot(NOW+timedelta(minutes=31))
        state = self.store.market_state()
        first, last = state["loss_checks"]
        self.assertIn("1/1 → 1/1", source_audit.trend(state, "excluded"))
        for row in (first[:2], first[:2]+[True, {"duplicate":1}],
                    first[:2]+[1, {"duplicate":2}], first[:2]+[1, {"duplicate":True}],
                    first[:2]+[1, {"other":1}]):
            state["loss_checks"] = [row, last]
            report = source_audit.trend(state, "excluded")
            self.assertIn("Повторная причина — дубли", report)
            self.assertNotIn("→", report)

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
        for fields in [{"feed":"fl","slot":slot-1},{"feed":"fl","slot":slot,"url":"https://example.org"},{}]:
            market.collect(self.store,self.s,{"payload":fields},NOW)
        job = {"payload":{"slot":slot,"feed":"fl"}}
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

    def test_challenge_distinct_from_denial(self):
        self.load.side_effect = market.ChallengeRequired("challenge")
        with self.assertRaisesRegex(RuntimeError,"blocked"):
            self.run_slot()
        self.assertEqual(self.store.market_state()["reason"],"challenge")
        self.assertIsNone(market.schedule(self.store,self.s,NOW+timedelta(days=2)))
        self.assertIsNone(self.store.claim_notification())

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

    def test_separate_sources_and_feedback(self):
        self.s = replace(self.s,extra_feeds=("wl","dev"))
        self.load.side_effect = SafeFetchError("Public source access denied")
        with self.assertRaises(RuntimeError):
            self.run_slot()
        self.load.side_effect = None
        self.load.return_value = dict(response(item(111,url="https://www.weblancer.net/freelance/tasks-23/excel-111/")),
                                      final_url=market.FEEDS["wl"][1])
        self.assertTrue(market.schedule(self.store,self.s,NOW,"wl"))
        job = self.store.next_job()
        market.collect(self.store,self.s,job,NOW)
        self.assertEqual(self.load.call_args.args,(market.FEEDS["wl"][1],{"www.weblancer.net"}))
        self.assertIsNone(market.schedule(self.store,self.s,NOW,"other"))
        self.assertIn("№w111",market.panel(self.store,self.s,42,now=NOW))
        market.panel(self.store,self.s,42,"w111 -",NOW)
        self.assertNotIn("№w111",market.panel(self.store,self.s,42,now=NOW))
        self.assertNotIn("votes",self.store.market_state())
        self.assertTrue(self.store.market_state()["blocked"])
        self.assertIsNone(market.schedule(self.store,self.s,NOW+timedelta(days=1),"fl"))

    def test_recover_xml_with_mislabeled_mime_but_never_follow_html(self):
        self.load.return_value = dict(response(item()),content_type="text/html")
        self.run_slot()
        self.assertIn("111",self.store.market_state()["cards"])
        self.load.return_value["body"]=b"<html>blocked</html>"
        with self.assertRaisesRegex(RuntimeError,"blocked"):
            self.run_slot(NOW+timedelta(minutes=31))
        self.assertEqual(self.store.market_state()["reason"],"html")

    def test_filtered_json(self):
        self.s = replace(self.s,project_feed=False,extra_feeds=("dev",))
        url = "https://devremotely.com/jobs/"
        meta = dict(type="freelance",remote=True, location="Remote · Worldwide")
        project = dict(title="CRM automation",url=url+"data",tags=["API"],_job=meta,
                       date_published="2026-12-19T05:00:00.000Z")
        items = [project,dict(project,url=url+"unsafe",content_text="Please pay a deposit first"),
                 dict(project,url=url+"onsite",_job=dict(meta,remote=False)),
                 dict(project,url=url+"limited",_job=dict(meta,location="United States")),
                 dict(project,url=url+"career",_job=dict(meta,type="full_time")),
                 dict(project,url="https://evil.test/path"),dict(project,url=url+"old",date_published="2026-11-01T05:10:00Z")]
        self.load.return_value = dict(content_type="application/feed+json",status=200,final_url=market.FEEDS["dev"][1],
                                      text=json.dumps({"items":items}))
        self.assertTrue(market.schedule(self.store,self.s,NOW,"dev"))
        job = self.store.next_job()
        market.collect(self.store,self.s,job,NOW)
        self.assertEqual(self.load.call_args.args,(market.FEEDS["dev"][1],{"devremotely.com"}))
        state = self.store.market_state("dev")
        self.assertEqual(state["stats"]["match"],1)
        number, = state["cards"]
        self.assertEqual(state["stats"]["outcomes"],dict(match=1,policy=1,kind=2,region=1,invalid=1,age=1))
        self.assertIn("регион — 1",market.funnel(self.store,self.s,42))
        self.assertNotIn("deposit",market.funnel(self.store,self.s,42))
        with self.assertRaises(PermissionError):
            market.funnel(self.store,self.s,77)
        self.assertIn("Hello!",market.panel(self.store,self.s,42,number,NOW))
        self.assertNotIn("CRM automation",str(state))

    def test_duplicate_group_and_invalid_dates(self):
        item = dict(url="https://devremotely.com/jobs/test",title="CRM",date_published=NOW.isoformat(),
                    _job=dict(remote=True,type="freelance",location="Worldwide"))
        items = [item,item,item,dict(item,url=item["url"]+"2",date_published=None)]
        stats,_,picks = market.parse_jobs(json.dumps({"items":items}),NOW)
        self.assertFalse(picks)
        self.assertEqual(stats["outcomes"],dict(duplicate=3,date=1))

    def test_funnel_empty_and_private_alias(self):
        self.s = replace(self.s,project_feed=False,extra_feeds=("dev",))
        self.store.update_market(lambda s:s.update(status="ok",stats={"read":0,"match":0}) or True,"dev")
        bot = TelegramBot(self.s,self.store)
        bot.send = Mock()
        bot._handle({"message":{"text":"Почему нет заказов?","message_id":2,"from":{"id":42},
                               "chat":{"id":42,"type":"private"}}})
        self.assertIn("пустой список до отбора",bot.send.call_args.args[1])
        self.assertIsNone(self.store.next_job())

    def test_contract_is_separate_from_freelance(self):
        with patch.dict(os.environ, {"SKYNET_EXTRA_PROJECT_FEEDS":"wl,dev,contract,other"},clear=True):
            self.assertEqual(market.enabled(Settings.from_env()),("wl","dev","contract"))
        job = dict(url="https://devremotely.com/jobs/excel-consultant",title="Excel audit",
                   date_published=NOW.isoformat(),_job=dict(remote=True,type="contract",location="Worldwide"))
        body = json.dumps({"items":[job]})
        self.assertEqual(market.parse_jobs(body,NOW)[0]["match"],0)
        selected = market.parse_jobs(body,NOW,"contract")[2]
        self.assertEqual(len(selected),1)
        self.assertTrue(next(iter(selected)).startswith("c"))

    def test_contractor_expiry_and_restrictions(self):
        self.s = replace(self.s,project_feed=False,extra_feeds=("him",))
        root = "https://himalayas.app/companies/example/jobs/"
        stamp = int(NOW.timestamp())
        base = dict(guid=root+"automation",title="Automation",employmentType="Contractor",
                    pubDate=stamp-8200,expiryDate=stamp+100,locationRestrictions=["Russia"],
                    timezoneRestrictions=[3],description="We need a CRM migration and API integration.")
        jobs = [base,dict(base,guid=root+"wrong",employmentType="Full Time"),
                dict(base,guid=root+"expired",expiryDate=stamp),
                dict(base,guid=root+"wrong-area",locationRestrictions=["US"]),
                dict(base,guid=root+"notime",timezoneRestrictions=[-6]),
                dict(base,guid=root+"wrong-topic",description="Use Excel sometimes."),
                dict(base,guid=root+"outside",pubDate=stamp-49*3600),
                dict(base,guid="https://example.net/no")]
        self.load.return_value = dict(content_type="application/json",status=200,final_url=market.FEEDS["him"][1],
                                      body=json.dumps({"jobs":jobs}).encode())
        self.assertTrue(market.schedule(self.store,self.s,NOW,"him"))
        market.collect(self.store,self.s,self.store.next_job(),NOW)
        self.assertIsNone(market.schedule(self.store,self.s,NOW+timedelta(minutes=59),"him"))
        self.assertTrue(market.schedule(self.store,self.s,NOW+timedelta(minutes=60),"him"))
        counts = self.store.market_state("him")["stats"]["outcomes"]
        self.assertEqual(counts,dict(match=1,kind=1,expired=1,region=1,zone=1,topic=1,age=1,invalid=1))
        cards = self.store.market_state("him")["cards"]
        self.assertEqual(len(cards),1)
        n, = cards
        self.assertEqual(cards[n]["topics"],["CRM","API"])
        self.assertNotIn("description",cards[n])
        self.assertIn("Himalayas · обновлено",market.panel(self.store,self.s,42,n,NOW))
        self.assertNotIn(root,market.panel(self.store,self.s,42,"",NOW+timedelta(seconds=100)))
