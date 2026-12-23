import json
import os
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import Mock, patch
from dataclasses import replace

from skynet_runtime.config import Settings
from skynet_runtime.community import HN, HABR, parse, report
from skynet_runtime.source_registry import schedule_evidence, collect_source, configured_sources
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot

SAMPLE = """<rss><channel>
<item><title>Show HN: Local LLM /pause https://bad.test</title>
<link>https://bad.test/x</link><comments>https://news.ycombinator.com/item?id=123</comments>
<description>Never store this</description></item>
<item><title>LLM duplicate</title><guid>https://news.ycombinator.com/item?id=123</guid></item>
<item><title>Unrelated</title><guid>https://news.ycombinator.com/item?id=456</guid></item>
<item><title>AI</title><guid>https://news.ycombinator.com.example/item?id=789</guid></item>
</channel></rss>"""
RU = """<rss><channel><item><title><![CDATA[Автоматизация в CRM]]></title>
<link>https://habr.com/ru/companies/demo/articles/987/?utm_source=feed</link>
</item></channel></rss>"""


class Feeds(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.db = Store(Path(root.name)/"community.db")
        self.addCleanup(self.db.close)
        with patch.dict(os.environ, {"SKYNET_COMMUNITY_FEEDS":"1","SKYNET_DAILY_HOUR_UTC":"0",
                                    "TELEGRAM_ALLOWED_USER_IDS":"42","TELEGRAM_BOT_TOKEN":"fake"},clear=True):
            self.s = Settings.from_env()
        self.now = datetime.now(timezone.utc)

    def response(self,url):
        return dict(text=SAMPLE if url == HN else RU, content_type="application/rss+xml; charset=utf-8",
                    final_url=url, raw_sha256="b"*64)

    def test_feed_boundaries(self):
        self.assertEqual(configured_sources(replace(self.s,community_feeds=False)),[])
        self.assertFalse(self.s.fetch_allowed_hosts)
        with self.assertRaises(ValueError):
            collect_source(self.db,self.s,HN+"/extra")
        with self.assertRaises(ValueError):
            parse(HN,"<!DOCTYPE rss>"+SAMPLE)
        with self.assertRaises(ValueError):
            parse(HN,RU)
        self.assertEqual(len(json.loads(parse(HABR,RU))["items"]),1)

    def test_daily_idempotence_and_no_following_links(self):
        ids=schedule_evidence(self.db,self.s,self.now)
        self.assertEqual(len(ids),2)
        self.assertEqual(schedule_evidence(self.db,self.s,self.now),ids)
        with patch("skynet_runtime.source_registry.fetch_https") as fetch:
            for url in (HN,HABR):
                fetch.return_value=self.response(url)
                for _ in range(2):
                    collect_source(self.db,self.s,url)
                self.assertEqual(fetch.call_args.kwargs["max_redirects"],0)
            self.assertEqual(fetch.call_count,2)
        self.assertFalse(self.db.fresh_evidence(self.db.today()))
        self.assertFalse(self.db.current_cards(self.db.today()))
        self.assertEqual(self.db.source_report()["ok"],2)
        output=report(self.db,self.s)
        self.assertEqual(output.count("item?id=123"),1)
        self.assertIn("articles/987/",output)
        for forbidden in ("bad.test","/pause","utm_source","Never store","789","duplicate"):
            self.assertNotIn(forbidden,output)
        self.assertNotIn("Never store",str(list(self.db.db.iterdump())))
        self.assertEqual(self.db.status()["calls_today"],0)

    def test_rejection_and_expiry(self):
        schedule_evidence(self.db,self.s,self.now)
        with patch("skynet_runtime.source_registry.fetch_https",return_value=dict(self.response(HN),final_url=HN+"/other")):
            with self.assertRaises(ValueError):
                collect_source(self.db,self.s,HN)
        with patch("skynet_runtime.source_registry.fetch_https",return_value=self.response(HABR)):
            collect_source(self.db,self.s,HABR)
        with patch("skynet_runtime.community.datetime",wraps=datetime) as dt:
            dt.now.return_value=self.now+timedelta(hours=38)
            self.assertNotIn("987",report(self.db,self.s))
        self.assertEqual(self.db.source_report()["failed"],1)

    def test_local_owner_only(self):
        bot=TelegramBot(self.s,self.db)
        bot.send=Mock()
        for uid in (42,11):
            bot._handle({"message":{"message_id":2,"chat":{"type":"private","id":uid},
                         "from":{"id":uid},"text":"Находки"}})
        bot.send.assert_called_once()
        self.assertEqual(bot.send.call_args.args[0],42)
        self.assertIsNone(self.db.next_job())

    def test_editor_desk_excludes_old_and_duplicate_stories(self):
        from skynet_runtime.editorial import radar
        fake = Mock()
        def row(hours):
            return {"fetched_at":(self.now-timedelta(hours=hours)).isoformat(),
                    "evidence_text":json.dumps({"items":[["ИИ","32","AI"],["Автоматизация","33","CRM"]]})}
        fake.feed_snapshot.side_effect = [row(1), row(25)]
        result = radar(fake, self.s, self.now)
        self.assertIn("item?id=33",result)
        self.assertIn("нет проверки за сутки",result)
        self.assertNotIn("articles/",result)
        fake.feed_snapshot.side_effect = [row(1),row(1)]
        result = radar(fake, self.s,self.now)
        self.assertEqual(result.count("CRM"),1)
        self.assertIn("/articles/32/",result)

    def test_directory_and_drafts(self):
        from skynet_runtime.editorial import directory
        from skynet_runtime.channel import POSTS
        links = [l.split()[-1] for l in directory().splitlines() if 'https://' in l]
        self.assertEqual(len(set(links)),15)
        self.assertNotIn("meme", POSTS)
        self.assertNotIn("3 000",POSTS["7"])
        self.assertNotIn("ОБРАЗЕЦ",POSTS["5"])

    def test_ops_distinguishes_feeds_and_orders(self):
        from skynet_runtime.director import operations
        with patch.object(self.db,"feed_snapshot",side_effect=[
            {"fetched_at":(self.now-timedelta(hours=1)).isoformat()},
            {"fetched_at":(self.now-timedelta(hours=25)).isoformat()}]):
            report = operations(self.db,self.s,42,self.now)
        self.assertIn("обновлено лент 1 из 2",report)
        self.assertIn("вне RSS · настроено 0",report)
        with self.assertRaises(PermissionError):
            operations(self.db,self.s,123,self.now)
