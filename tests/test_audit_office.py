import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from skynet_runtime import audit, office, autonomy, owner_plan, mission
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot
from inventory import scan


class Roadmap(unittest.TestCase):
    def setUp(self):
        self.plan = owner_plan.checked(json.loads(Path(audit.__file__).with_name("owner_agenda.json").read_text()))
        self.root = next(t for t in self.plan["tasks"] if t["id"] == audit.ROOT)

    def test_plan_documents(self):
        self.assertEqual(len(audit.STEPS), 100)
        self.assertEqual(sum(audit.PLAN["weights"].values()), 100)
        self.assertEqual(len(set(audit.PLAN["first"])), 15)
        doc = Path(audit.__file__).parents[1].joinpath("AUDIT.md").read_text()
        for i, step in audit.STEPS.items():
            self.assertIn(f"{i}. {step}.", doc)
        self.assertIn("30%", mission.WORKSTREAMS)

    def test_rebuild_ignores_import_side_effects(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            (root/"a.py").write_text("from . import b\nraise RuntimeError")
            (root/"b.py").write_text("from .a import unknown")
            self.assertEqual(scan(root), ({"a":["b"],"b":["a"]}, []))

    def test_tree_and_waiting(self):
        graph = autonomy.GRAPH
        rows = audit.queue_view(self.plan,graph,{"queue":"running","matrix":"done"})
        self.assertEqual(len({r["id"] for r in rows}),len(rows))
        self.assertEqual(next(r for r in rows if r["id"].endswith("/queue"))["needs"],[audit.ROOT+"/matrix"])
        self.assertEqual(next(r for r in rows if r.get("number")==9)["state"],"waiting")
        self.assertEqual(audit.next_brief(self.plan,graph,{})["number"],5)
        self.assertEqual(audit.next_brief(self.plan,graph,{},blocked=[5])["number"],61)
        self.assertEqual(audit.next_brief(self.plan,graph,{},completed={})["number"],21)
        self.assertEqual(audit.next_brief(self.plan,graph,{},completed=dict.fromkeys(range(1,101),True)),{})

    def test_stop_changed_version_or_missing_dependency(self):
        for change in (dict(status="blocked"), dict(audit="stale"), dict(after="missing"),
                       dict(after=[]), dict(source="site")):
            plan = dict(tasks=[dict(self.root,**change)])
            self.assertFalse(audit.next_brief(plan,{},{}))
        self.assertFalse(audit.next_brief(owner_plan._Plan(self.plan,"",True),{},{}))

    def test_private_export_and_inert_markup(self):
        info = dict(at="2026-12-22T21:40:00+00:00",sha="1234",paused=True,workers=7,
                    capacity=8,queued=3,active=[],recent=["SECRET"],development=False,
                    cycle=dict(steps=[dict(label="<script>",state="done")],brief=dict(goal="SECRET")))
        self.root["title"]="SECRET"
        self.plan["tasks"].append(dict(id="new",title="SECRET",source="site",status="doing",priority="normal"))
        page=office.render(info,self.plan).decode()
        for fragment in ("23.12.2026 00:40","7/8","&lt;script&gt;","Пауза","default-src 'none'",audit.STEPS[100]):
            self.assertIn(fragment,page)
        for fragment in ("<script","SECRET","https://","<form","src="):
            self.assertNotIn(fragment,page)

    def test_only_direct_owner_receives_html_without_model(self):
        with TemporaryDirectory() as d:
            store=Store(d+"/db")
            try:
                settings=SimpleNamespace(telegram_bot_token="dummy",telegram_allowed_user_ids={42})
                bot=TelegramBot(settings,store)
                msg=dict(text="/office",message_id=13,chat={"id":42,"type":"private"},**{"from":{"id":42}})
                with patch("urllib.request.urlopen") as send, patch.object(bot,"send") as reply:
                    send.return_value.__enter__.return_value.read.return_value=b'{"ok":true}'
                    for chat in [dict(id=41,type="private"),dict(id=42,type="group")]:
                        bot._handle(dict(message=dict(msg,chat=chat)))
                    bot._handle(dict(message=dict(msg,chat={"id":41,"type":"private"},**{"from":{"id":41}})))
                    send.assert_not_called()
                    bot._handle(dict(message=msg))
                    send.assert_called_once()
                    payload=send.call_args.args[0].data
                    self.assertIn(b"Skynet-Office.html",payload)
                    self.assertIn(b"<!doctype html>",payload)
                    self.assertNotIn(b"dummy",payload)
                    self.assertIsNone(store.next_job())
                    reply.assert_not_called()
            finally:
                store.close()
