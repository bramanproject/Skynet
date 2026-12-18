import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from skynet_runtime.demand import shortlist, screen, report
from skynet_runtime.source_registry import schedule_evidence, collect_source
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot
from datetime import datetime, timezone

DAY = date(2026, 12, 18)
DATA = json.loads((Path(__file__).resolve().parents[1] / 'research/fl_sample_2026-12-18.json').read_text())
URL = DATA[-1]["url"]
TEXT = DATA[-1]["text"]


class DemandTests(unittest.TestCase):
    def test_december_snapshot(self):
        rows = shortlist(DATA + DATA, DAY)
        self.assertEqual(len(rows), 7)
        self.assertEqual([r['id'] for r in rows if r['status']=='candidate'], ['5532501'])
        self.assertEqual(sum(r['status']=='assigned' for r in rows), 3)
        self.assertEqual(sum(r['status']=='manual' for r in rows), 2)
        self.assertTrue(rows[-1]['negotiable'])

    def test_untrusted_origin_or_query(self):
        for url in (URL + '?q=1', URL.replace('www.fl.ru','www.fl.ru.example'), URL.replace('https','http')):
            self.assertIsNone(screen(url, TEXT, DAY))

    def test_dates_and_ambiguous_status(self):
        for text, status in [(TEXT*2, "unknown"), (TEXT.replace("15.12","37.12"),"unknown"),
                             (TEXT.replace("15.12","19.12"),"future"), (TEXT.replace("15.12","10.12"),"old"),
                             (TEXT.replace("Откликнуться",""),"unknown"), (TEXT+" Заказ закрыт","closed")]:
            self.assertEqual(screen(URL, text, DAY)['status'], status)

    def test_site_navigation_does_not_trigger_review(self):
        self.assertEqual(screen(URL, 'Регистрация '+TEXT.replace("Опубликован","Необходимо выполнить Опубликован")+' SMS', DAY)['status'], 'candidate')
        self.assertEqual(screen(URL, TEXT.replace("Опубликован","Прокси Опубликован"), DAY)['status'], 'manual')

    def test_conflicting_slugs(self):
        other = dict(url=URL.replace("integratsiya","other"), text=TEXT+" Исполнитель определён")
        for cards in ([other,DATA[-1]], [DATA[-1],other]):
            self.assertEqual(shortlist(cards,DAY)[0]['status'],'assigned')

    def test_persistent_cache_and_telegram(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"pilot.db"
            s = SimpleNamespace(evidence_sources=(URL,), fetch_allowed_hosts={"www.fl.ru"}, daily_hour_utc=0,
                                telegram_bot_token="dummy", telegram_allowed_user_ids={42})
            with patch.object(Store, 'today', return_value=DAY.isoformat()), patch.object(
                    Store, 'now', return_value='2026-12-18T11:00:00+00:00'):
                store = Store(path)
                schedule_evidence(store, s, datetime(2026,12,18,11,tzinfo=timezone.utc))
                with patch("skynet_runtime.source_registry.fetch_https", return_value=dict(
                        text='<p>'+TEXT+'</p>', final_url=URL, raw_sha256='a'*64, content_type='text/html')) as fetch:
                    for _ in range(2):
                        collect_source(store,s,URL)
                    fetch.assert_called_once()
                store.close()
                store = Store(path)
                try:
                    bot = TelegramBot(s,store)
                    bot.send = Mock()
                    for user in [17,42]:
                        bot._handle({"message":{"message_id":9,"text":"/demand","from":{"id":user},
                                                "chat":{"id":user,"type":"private"}}})
                    bot.send.assert_called_once()
                    self.assertEqual(bot.send.call_args.args[1].count(URL), 1)
                    self.assertNotIn("amoCRM", bot.send.call_args.args[1])
                    self.assertEqual(store.status()['calls_today'],0)
                    with patch.object(store, "today", return_value="2026-12-19"):
                        self.assertNotIn(URL, report(store,s))
                    s.evidence_sources=()
                    self.assertNotIn(URL, report(store,s))
                finally:
                    store.close()
