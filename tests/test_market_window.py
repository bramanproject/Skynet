from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from skynet_runtime import market, market_window as window
from skynet_runtime.safe_fetch import SafeFetchError
from skynet_runtime.store import Store

NOW = datetime(2026,12,19,23,45,tzinfo=timezone.utc)
STAMP = int(NOW.timestamp())


class WindowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"db"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        self.s = SimpleNamespace(telegram_allowed_user_ids={42},project_feed=True,extra_feeds=())

    def collect(self, minute, numbers, error=None):
        now = NOW+timedelta(minutes=minute)
        items = "".join(f"<item><title>CRM private</title><link>https://www.fl.ru/projects/{n}/sample.html</link>"
                        f"<pubDate>{format_datetime(now)}</pubDate></item>" for n in numbers)
        data = dict(body=("<rss><channel>"+items+"</channel></rss>").encode(),
                    final_url=market.URL,content_type="application/rss+xml")
        job = {"payload":{"feed":"fl","slot":int(now.timestamp())//market.INTERVAL}}
        with patch.object(market,"fetch_https",return_value=data,side_effect=error):
            return market.collect(self.store,self.s,job,now)

    def test_daily_reason_dedup_and_old_snapshots(self):
        sample = window.observation
        history = {"dev":[sample("dev",STAMP-50,["d1","d2"],[],{"d1":"age","d2":"kind"}),
                          sample("dev",STAMP-10,["d3"],[])],
                   "contract":[sample("contract",STAMP,["c1","c2"],["c2"],{"c1":"region"})],
                   "him":[sample("him",STAMP-window.DAY,["h7"],[],{"h7":"age"})]}
        self.assertEqual(window.rejections(history,STAMP),{"region":1,None:1})

    def test_repeated_rejections_survive_restart(self):
        self.collect(0,[101,101])
        self.collect(30,[101,101])
        later = Store(self.path)
        self.addCleanup(later.close)
        now = NOW+timedelta(minutes=30)
        self.assertIn("повтор ссылки — 1",market.funnel(later,self.s,42,now))
        self.assertEqual(len(later.market_histories(("fl",))["fl"][-1]),3)
        self.collect(60,[101])
        self.assertNotIn("Ни разу не прошли",market.funnel(later,self.s,42,NOW+timedelta(hours=1)))

    def test_midnight_restart_and_repeated_pages(self):
        self.collect(0,[101,102])
        self.collect(30,[102,103])
        self.collect(30,[104])
        self.collect(60,[])
        later = Store(self.path)
        self.addCleanup(later.close)
        now = NOW+timedelta(hours=1)
        result = market.daily_stats(later,self.s,now)
        self.assertEqual(result,dict(links=3,projects=3,contracts=0,feeds={"fl":(3,3,3)}))
        self.assertIn("проектов — 3",market.funnel(later,self.s,42,now))
        with self.assertRaises(PermissionError):
            market.funnel(later,self.s,43,now)
        data = str(later.market_histories(("fl",)))
        for text in ("https","sample.html","private","CRM","votes"):
            self.assertNotIn(text,data)
        self.assertEqual(market.daily_stats(later,self.s,NOW+timedelta(days=1))["projects"],2)

    def test_failed_attempt_does_not_replace_a_success(self):
        self.collect(0,[101])
        with self.assertRaises(RuntimeError):
            self.collect(30,[],SafeFetchError("Public source access denied"))
        now = NOW+timedelta(minutes=30)
        self.assertEqual(market.daily_stats(self.store,self.s,now)["feeds"],{"fl":(1,1,1)})
        self.assertIn("остановлен",market.funnel(self.store,self.s,42,now))
        self.assertFalse(market.overview(self.store,self.s,42,now)[1])
        self.assertFalse(market.daily_stats(self.store,self.s,NOW+timedelta(days=1))["feeds"])

    def test_conflicting_duplicates_are_not_matches(self):
        self.collect(0,[101,101])
        self.assertEqual(market.daily_stats(self.store,self.s,NOW)["feeds"]["fl"],(1,1,0))

    def test_empty_response_vs_no_coverage(self):
        self.assertIn("нет успешных",market.funnel(self.store,self.s,42,NOW))
        self.collect(0,[])
        self.assertEqual(market.daily_stats(self.store,self.s,NOW)["feeds"]["fl"],(1,0,0))
        self.s.project_feed = False
        self.assertFalse(market.daily_stats(self.store,self.s,NOW)["feeds"])

    def test_contract_precedence_and_exact_bounds(self):
        sample = window.observation
        histories = {"dev":[sample("dev",STAMP,["d50","d51"],["d50","d51"])],
                     "contract":[sample("contract",STAMP,["c50"],["c50"])],
                     "him":[sample("him",STAMP,["h51"],["h51"])],
                     "wwr":[sample("wwr",STAMP,["r50"],["r50"])],
                     "wl":[sample("wl",STAMP-window.DAY,["w51"],["w51"])],
                     "fl":[sample("fl",STAMP+1,["51"],["51"])]}
        answer = window.summarize(histories,STAMP)
        self.assertEqual((answer["links"],answer["projects"],answer["contracts"]),(4,1,3))
        self.assertEqual(len(answer["feeds"]),4)

    def test_transaction_rejects_stale_result_and_rolls_back(self):
        sample = window.observation("fl",STAMP,["11"],["11"])
        self.store.update_market(lambda state:None,observation=sample)
        self.assertFalse(self.store.market_histories(("fl",)))
        with patch.object(window,"append",side_effect=ValueError):
            with self.assertRaises(ValueError):
                self.store.update_market(lambda state:state.update(success=STAMP) or 0,observation=sample)
        self.assertFalse(self.store.market_state())
        self.assertFalse(self.store.market_histories(("fl",)))

    def test_window_bounded_and_replay_safe(self):
        history = []
        for i in range(100):
            row = window.observation("fl",STAMP+i*1800,["1"],["1"])
            history = window.append(window.append(history,row),row)
        self.assertEqual(len(history),48)
        self.assertEqual(history[0][0],STAMP+52*1800)
