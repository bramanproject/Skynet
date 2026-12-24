from datetime import datetime,timedelta,timezone
from email.utils import format_datetime
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skynet_runtime import market,sales,wwr
from skynet_runtime.config import Settings
from skynet_runtime.store import Store

NOW = datetime(2026,12,19,14,tzinfo=timezone.utc)
ROOT = "https://weworkremotely.com/remote-jobs/"


def item(slug="test",title="CRM integration",kind="Contract",region="Anywhere in the World",
         desc="private test",when=NOW):
    return (f"<item><title>{title}</title><link>{ROOT}{slug}</link><pubDate>{format_datetime(when)}</pubDate>"
            f"<type>{kind}</type><region>{region}</region><description>{desc}</description></item>")


def feed(*rows):
    return ("<rss><channel>"+"".join(rows)+"</channel></rss>").encode()


class WwrTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Store(Path(tmp.name)/"db")
        self.addCleanup(self.db.close)
        with patch.dict(os.environ,{"TELEGRAM_BOT_TOKEN":"dummy","TELEGRAM_ALLOWED_USER_IDS":"42",
                                   "SKYNET_WWR_FEED":"1"},clear=True):
            self.s = Settings.from_env()

    def test_strict_filter_and_no_body(self):
        rows = [item(),item("limited",region="US"),item("bad",desc="pay deposit"),item("empty",region=""),
                item("not-remote",kind="Permanent"),item("other",title="Designer"),item("bad?url=1"),
                item("old",when=NOW-timedelta(days=2)),item("future",when=NOW+timedelta(seconds=1)),
                item("unknown",kind="",desc="contract negotiation"),item("bad-type",title="API contractor",kind="Full Time")]
        stats,seen,selected = wwr.parse(feed(*rows),NOW)
        self.assertEqual(len(selected),1)
        self.assertEqual(sum(stats["outcomes"].values()),len(rows))
        self.assertNotIn("private test",str(selected))
        self.assertEqual(stats["outcomes"]["region"],2)

    def test_duplicate_and_content(self):
        stats,_,rows = wwr.parse(feed(item(),item(),item("third",title="Freelance engineer",kind="",desc="API integration")),NOW)
        self.assertEqual(stats["outcomes"]["duplicate"],2)
        self.assertEqual(next(iter(rows.values()))["topics"],["API"])
        self.assertEqual(len(rows),1)

    def test_tracking_does_not_change_identity(self):
        tagged = item("job/?utm_source=wwr&amp;utm_medium=rss")
        self.assertEqual(wwr.parse(feed(tagged),NOW),wwr.parse(feed(item("job")),NOW))
        stats,seen,selected = wwr.parse(feed(tagged,item("job")),NOW)
        self.assertEqual((stats["outcomes"],len(seen),selected),({"duplicate":2},1,{}))

    def test_format_failure_explained_without_storing_links(self):
        rows = [item("hidden?utm_source=a&amp;utm_source=b"),item("hidden?url=x"),
                item("hidden?utm_medium=%2F"),item("hidden#abc"),item("hidden/../test"),
                item("hidden").replace(ROOT,ROOT.replace(".com/",".com.example/")),
                item("hidden").replace("</link>","</link><link/>"),item("hidden?token=abc")]
        self.assertTrue(market.schedule(self.db,self.s,NOW,"wwr"))
        with patch.object(market,"fetch_https",return_value=dict(final_url=wwr.URL,body=feed(*rows),
                content_type="application/rss+xml")):
            with self.assertRaisesRegex(RuntimeError,"wwr format"):
                market.collect(self.db,self.s,self.db.next_job(),NOW)
        state = self.db.market_state("wwr")
        self.assertEqual(state["stats"]["outcomes"],dict(link_query=3,link_path=2,link_origin=1,
                                                       link_field=1,link_policy=1))
        report = market.funnel(self.db,self.s,42,NOW)
        self.assertIn("неизвестные параметры ссылки — 3",report)
        self.assertNotIn("hidden",str(state)+report)
        self.assertIsNone(market.schedule(self.db,self.s,NOW+timedelta(minutes=59),"wwr"))

    def test_limits(self):
        for raw in [b"<!DOCTYPE rss><rss><channel/></rss>",b"x"*(wwr.LIMIT+1),feed(item()*251),b"\x00",b"<html/>"]:
            with self.assertRaises(ValueError):
                wwr.parse(raw,NOW)

    def test_fixed_source_draft_feedback_and_expiry(self):
        self.assertEqual(market.enabled(self.s),("wwr",))
        self.assertTrue(market.schedule(self.db,self.s,NOW,"wwr"))
        with patch.object(market,"fetch_https",return_value=dict(final_url=wwr.URL,body=feed(item()),
                content_type="application/rss+xml")) as fetch:
            market.collect(self.db,self.s,self.db.next_job(),NOW)
            self.assertEqual(fetch.call_args.args,(wwr.URL,{"weworkremotely.com"}))
            self.assertEqual(fetch.call_args.kwargs["max_redirects"],0)
        self.assertIsNone(market.schedule(self.db,self.s,NOW+timedelta(minutes=59),"wwr"))
        self.assertTrue(market.schedule(self.db,self.s,NOW+timedelta(hours=1),"wwr"))
        number, = self.db.market_state("wwr")["cards"]
        self.assertIn("We Work Remotely",market.panel(self.db,self.s,42,number,NOW))
        sales.update(self.db,self.s,NOW)
        report = sales.panel(self.db,self.s,42,now=NOW)
        for text in ("We Work Remotely","Контрактная вакансия","Hello!",ROOT):
            self.assertIn(text,report)
        market.panel(self.db,self.s,42,number+" -",NOW)
        self.assertNotIn(ROOT,sales.panel(self.db,self.s,42,now=NOW))

    def test_default_off(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertNotIn("wwr",market.enabled(Settings.from_env()))

class PrivateOfferSignals(unittest.TestCase):
    def test_wwr_signal_reaches_private_criterion_without_text(self):
        from skynet_runtime import offer_rules, self_build
        note = "Flag duplicate email addresses before import"
        _, _, rows = wwr.parse(feed(item(desc=note),item("other",region="US",desc=note)), NOW)
        (number, row), = rows.items()
        self.assertEqual(row["probe"],["duplicate","email"])
        self.assertNotIn(note.lower(),str(row).lower())
        with patch.object(self_build,"active_program",return_value=offer_rules.synthesize("CRM")):
            self.assertIn("repeated email",sales._offer_check(type("Store",(),{"is_paused":lambda _:False})(),
                          number,"CRM",row))

    def test_without_signal_preserves_previous_signature(self):
        _, _, rows = wwr.parse(feed(item(desc="review duplicate SKUs")), NOW)
        self.assertNotIn("probe",next(iter(rows.values())))

    def test_actionable_contract_body_with_neutral_title(self):
        import json
        from skynet_runtime import desk_loop, work_probe
        from unittest.mock import Mock
        for text, topic in [
                ("Please deduplicate our CRM records by email", "CRM"),
                ("Reconcile amounts in our Excel spreadsheet", "Таблицы"),
                ("Clean up duplicate emails in the CRM export", "CRM"),
                ("Skills needed: Excel, CRM, email", None),
                ("Experience required to deduplicate CRM contacts", None),
                ("Do not reconcile amounts in our Excel spreadsheet", None),
                ("Deduplicate CRM records by email is not required", None),
                ("Deduplicate CRM records by email. US only", None)]:
            with self.subTest(text=text):
                job = dict(url="https://devremotely.com/jobs/sample",title="Project assistant",
                           date_published=NOW.isoformat(),content_text=text,
                           _job=dict(type="contract",remote=True,location="worldwide"))
                rows = market.parse_jobs(json.dumps(dict(items=[job])),NOW,"contract")[2]
                rss = wwr.parse(feed(item(title=job["title"],desc=text)),NOW)[2]
                for selected in (rows,rss):
                    self.assertEqual([r["topics"][0] for r in selected.values()],[topic] if topic else [])
                    for number, row in selected.items():
                        store, settings = Mock(), Mock()
                        store.is_paused.return_value = False
                        settings.telegram_allowed_user_ids = {42}
                        store.sales_snapshot.return_value = dict(version=sales.VERSION,samples={},day=NOW.date().isoformat(),
                            offers=[dict(signature=sales.signature(number,row))])
                        with patch.object(sales,"candidates",return_value=[(number,row)]):
                            self.assertFalse(work_probe.eligible(store,settings,42,NOW))
                            self.assertFalse(desk_loop.projects(store,settings,42,NOW))
                self.assertFalse(market.parse_jobs(json.dumps(dict(items=[job,job])),NOW,"contract")[2])
