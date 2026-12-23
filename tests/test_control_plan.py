import base64
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from skynet_runtime import mission, owner_plan as plan


class PlanTests(unittest.TestCase):
    def test_order_without_mutating_history(self):
        data = dict(priorities={}, reviews=[], tasks=[
            dict(id="a", source="telegram", priority="normal", status="planned", title="А"),
            dict(id="b", source="site", priority="urgent", status="doing", title="Б"),
            dict(id="c", source="chat", priority="direct", status="planned", title="В"),
            dict(id="d", source="chat", priority="direct", status="done", title="Г")])
        self.assertEqual([t["id"] for t in plan.ordered(plan.checked(data))],["c","b","a"])
        self.assertEqual(len(data["tasks"]),4)
        data["tasks"][0]["priority"]="direct"
        with self.assertRaises(ValueError):
            plan.checked(data)

    def test_failed_read_retains_last_plan(self):
        store=Mock()
        store.is_paused.return_value=False
        with patch.object(plan,"_next",0), patch.object(plan,"_remote",{"tasks":[]}), patch.object(
                plan,"enabled",return_value=True), patch.object(plan,"_read",side_effect=ValueError):
            plan.refresh(store)
            self.assertEqual(plan.current(), {"tasks":[]})

    def test_approval_requires_private_review_and_choice(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from skynet_runtime.store import Store
        settings=SimpleNamespace(telegram_allowed_user_ids={42})
        with TemporaryDirectory() as tmp:
            db=Store(Path(tmp)/"db")
            try:
                db.set_chat_access(42,True)
                with self.assertRaises(PermissionError):
                    plan.handle(db,settings,11,"/agenda")
                with patch.object(plan,"enabled",return_value=True), patch.object(plan,"_publish",return_value="ok") as send:
                    cmd="/approve 1 Улучшить поиск"
                    self.assertNotEqual(plan.handle(db,settings,42,cmd),"ok")
                    with db.db:
                        db.db.execute("INSERT INTO jobs(kind,payload,status,created_at,priority,owner_telegram_user_id,result) VALUES('deepseek_chat','{}','done',?,10,42,'Разбор поручения #1 · пример')",(db.now(),))
                    self.assertNotEqual(plan.handle(db,settings,42,cmd),"ok")
                    with db.db:
                        db.db.execute("UPDATE jobs SET payload=? WHERE id=1",(json.dumps({"owner_task":"обычно","text":"private"}),))
                    self.assertEqual(plan.handle(db,settings,42,cmd),"ok")
                    send.assert_called_once()
                    self.assertNotIn("private",str(send.call_args))
                    self.assertEqual(send.call_args[0][0]["priority"],"normal")
            finally:
                db.close()

    def test_approval_already_processed(self):
        data=dict(tasks=[dict(id="tg-2")])
        with patch.object(plan,"_remote",None),patch.object(plan,"_read",return_value=("abc",data)),patch.object(plan,"_request") as send:
            self.assertIn("уже",plan._publish(dict(id="tg-2")))
            send.assert_not_called()


class OwnerQueueIntegration(unittest.TestCase):
    def setUp(self):
        import os
        from datetime import datetime, timezone
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from skynet_runtime.config import Settings
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"db"
        self.now = datetime(2026, 12, 20, tzinfo=timezone.utc)
        with patch.dict(os.environ, {"TELEGRAM_ALLOWED_USER_IDS":"42"}, clear=True):
            self.settings = Settings.from_env()
        self.data = dict(priorities={}, reviews=[], tasks=[
            dict(id="site-1", source="site", priority="normal", status="planned", title="Карта"),
            dict(id="tg-2", source="telegram", priority="urgent", status="planned", title="Срочное"),
            dict(id="chat-3", source="chat", priority="direct", status="doing", title="Прямое")])
        self.sha = "a"*40
        for stub in (patch.object(plan, "_remote", None), patch.object(plan, "_next", 0),
                     patch.object(plan, "enabled", return_value=True),
                     patch("skynet_runtime.release._fetch_head", side_effect=lambda: ("read", self.sha)),
                     patch.object(plan, "_request", side_effect=self.read)):
            stub.start()
            self.addCleanup(stub.stop)
        self.open_db()

    def open_db(self):
        from skynet_runtime.store import Store
        from skynet_runtime.telegram import TelegramBot
        self.db = Store(self.path)
        self.addCleanup(self.db.close)
        self.bot = TelegramBot(self.settings, self.db)
        self.bot.send = Mock()
        plan._remote = None
        plan.restore(self.db)
        self.refresh()

    def read(self, method, url):
        self.assertEqual(method, "GET")
        self.assertTrue(url.endswith("?ref=" + self.sha))
        return json.loads(json.dumps(self.data))

    def refresh(self):
        plan._next = 0
        plan.refresh(self.db)

    def query(self, text):
        self.bot.send.reset_mock()
        self.bot._handle({"message":{"message_id":1, "from":{"id":42},
                          "chat":{"type":"private", "id":42}, "text":text}})
        self.bot.send.assert_called_once()
        return self.bot.send.call_args.args[1]

    def test_late_duplicate_does_not_enter_plan_cache_or_dialogue(self):
        from skynet_runtime import web_dialogue
        self.data["tasks"][2]["status"] = "done"
        self.data["tasks"].append(dict(id="site-2", source="site", priority="urgent",
                                       status="doing", title="Поздний дубль"))
        self.refresh()
        self.assertIn("site-2", str(self.cache_record()["data"]))
        self.sha = "b"*40
        self.data["reviews"] = [
            dict(id="site-1", seq=1, section="strategy", answer="private-original"),
            dict(id="site-2", seq=2, section="strategy", answer="private-copy",
                 blocked=False, duplicate_of="site-1")]
        self.refresh()
        self.assertEqual(plan.current()["tasks"], self.data["tasks"])
        self.assertEqual(plan.current()["reviews"], self.data["reviews"])
        self.assertEqual([t["id"] for t in plan.ordered(plan.current())], ["tg-2", "site-1"])
        self.assertNotIn("Поздний дубль", self.query("/agenda"))
        self.assertIn("Срочное", self.query("/plan"))
        facts = web_dialogue._snapshot(self.db, 42)[2]
        self.assertIn("Другие поручения без текста · 3", facts)
        self.assertNotIn("private-", str(facts))
        cached = self.cache_record()["data"]
        self.assertEqual(cached["reviews"], [])
        self.assertNotIn("site-2", str(cached))
        self.db.close()
        with patch.object(plan, "_request", side_effect=OSError):
            self.open_db()
            self.assertTrue(plan.current().cached)
            self.assertNotIn("Поздний дубль", self.query("/agenda"))
            self.assertEqual([t["id"] for t in plan.ordered(plan.current())], ["tg-2", "site-1"])

    def test_duplicate_never_approves_original_and_only_fresh_review_restores_choice(self):
        self.data["tasks"][2]["status"] = "done"
        self.data["tasks"][0]["priority"] = "urgent"
        review = dict(id="site-1", seq=2, section="strategy", duplicate_of="original")
        self.data["reviews"] = [dict(id="original", seq=1, section="strategy"), review]
        self.refresh()
        self.assertEqual([t["id"] for t in plan.ordered(plan.current())], ["tg-2"])
        del review["duplicate_of"]
        review["blocked"] = True
        self.sha = "b"*40
        self.refresh()
        self.assertEqual([t["id"] for t in plan.ordered(plan.current())], ["tg-2"])
        review["blocked"] = False
        self.sha = "c"*40
        self.refresh()
        self.assertEqual([t["id"] for t in plan.ordered(plan.current())], ["site-1", "tg-2"])
        self.assertEqual(plan.next_line().count("site-1"), 1)
        self.assertIsNone(self.db.next_job())

    def test_review_cannot_hide_telegram_chat_or_archive(self):
        self.data["tasks"][0]["status"] = "done"
        self.data["reviews"] = [dict(id=t["id"], duplicate_of="other") for t in self.data["tasks"]]
        self.refresh()
        rows = plan.ordered(plan.current(), active=False)
        self.assertEqual([t["id"] for t in rows], ["chat-3", "tg-2", "site-1"])
        self.assertEqual(len(self.cache_record()["data"]["tasks"]), 3)

    def test_saved_report_follows_active_queue_after_reopen(self):
        from skynet_runtime.director import daily_review
        self.assertTrue(daily_review(self.db, self.settings, self.now))
        saved = self.db.latest_review(42)
        self.assertIn("Прямое", saved["report"])
        self.assertNotIn("История ·", self.query("/plan saved"))
        self.db.close()
        self.sha = "b"*40
        self.data["tasks"][2]["status"] = "done"
        self.open_db()
        self.assertIn("Срочное", self.query("/plan"))
        current, separator, history = self.query("/plan saved").partition("История ·")
        self.assertIn("Срочное", current)
        self.assertNotIn("Прямое", current)
        self.assertTrue(separator)
        self.assertIn(saved["report"], history)
        self.data["tasks"][0]["priority"] = "urgent"
        self.sha = "c"*40
        self.refresh()
        self.assertIn("Карта", self.query("/plan saved").partition("История ·")[0])
        self.assertEqual([x["id"] for x in plan.ordered(plan.current())], ["site-1","tg-2"])
        self.assertEqual(self.db.latest_review(42), saved)
        self.data["tasks"][0]["status"] = "blocked"
        self.data["tasks"][1]["status"] = "done"
        self.sha = "d"*40
        self.refresh()
        current = self.query("/plan saved").partition("История ·")[0]
        self.assertIn("Нет активных поручений", current)
        self.assertNotIn("Прямое", current)
        self.assertEqual(self.db.latest_review(42), saved)

    def test_history_does_not_hide_active_work(self):
        self.data["tasks"] = [
            dict(id=f"old-{i}", source="chat", priority="direct", status="done", title="Архив")
            for i in range(16)] + self.data["tasks"][:2]
        self.sha = "b"*40
        self.refresh()
        panel = self.query("/agenda")
        self.assertIn("Срочное", panel)
        self.assertLess(panel.index("Срочное"), panel.index("Карта"))
        self.assertLess(panel.index("Карта"), panel.index("Архив"))

    def test_equal_titles_and_bad_refresh_keep_last_valid_choice(self):
        from skynet_runtime.director import daily_review
        self.data["tasks"] = self.data["tasks"][:2]
        for task in self.data["tasks"]:
            task.update(title="Проверка", priority="urgent")
        self.sha = "b"*40
        self.refresh()
        daily_review(self.db, self.settings, self.now)
        saved = self.db.latest_review(42)
        self.data["tasks"][0]["status"] = "done"
        self.sha = "c"*40
        self.refresh()
        current = self.query("/plan saved").partition("История ·")[0]
        self.assertIn("tg-2", current)
        self.assertNotIn("site-1", current)
        self.data["tasks"][0]["priority"] = "direct"
        self.sha = "d"*40
        self.refresh()
        offline = self.query("/plan saved").partition("История ·")[0]
        self.assertRegex(offline, r" · сохранённая копия от [0-9-]+ [0-9:]+ UTC")
        import re
        self.assertEqual(re.sub(r" · сохранённая копия от [0-9-]+ [0-9:]+ UTC", "", offline), current)
        self.assertEqual(self.db.latest_review(42), saved)
        self.assertIsNone(self.db.next_job())

    def test_outage_after_restart_does_not_revive_finished_task(self):
        from skynet_runtime import agenda
        bundle = self.path.parent/"bundle.json"
        bundle.write_text(json.dumps(self.data), encoding="utf-8")
        self.data["tasks"][2]["status"] = "done"
        self.data["tasks"][1]["check"] = "omitted-field"
        self.data["reviews"] = [{"answer":"omitted-review"}]
        self.data["priorities"] = {"desk":"plan"}
        self.sha = "b"*40
        self.refresh()
        self.db.close()
        with patch.object(agenda, "FILE", bundle), patch.object(plan, "_request", side_effect=OSError):
            self.open_db()
            self.assertIn("Срочное", self.query("/plan"))
            self.assertNotIn("Прямое", self.query("/plan"))
            self.assertIn("Мастерская — следующий этап", self.query("/plan"))
            self.assertIn("UTC", self.query("/agenda"))
            self.assertNotIn("сверен с GitHub", self.query("/agenda"))
            self.assertNotIn("omitted", str(plan.current()))
        self.data["tasks"][1]["status"] = "done"
        self.sha = "c"*40
        self.refresh()
        self.assertIn("Карта", self.query("/plan"))
        self.assertIn("сверен с GitHub", self.query("/agenda"))

    def test_invalid_cache_and_disabled_access_never_supply_tasks(self):
        with patch.object(plan, "_remote", None), patch.object(plan, "enabled", return_value=False):
            plan.restore(self.db)
            self.assertIsNone(plan._remote)
        raw = self.db.db.execute("SELECT value FROM settings WHERE key=?", (plan._CACHE,)).fetchone()[0]
        record = json.loads(raw)
        record["data"]["tasks"][0]["priority"] = "direct"
        for value in ("bad", json.dumps(record), json.dumps(dict(json.loads(raw), sha="bad"))):
            with self.db.db:
                self.db.db.execute("UPDATE settings SET value=? WHERE key=?", (value, plan._CACHE))
            with patch.object(plan, "_remote", None), patch.object(plan, "_request") as network:
                plan.restore(self.db)
                self.assertIsNone(plan._remote)
                network.assert_not_called()

    def test_approval_lost_response_readback_and_stale_retry_after_restart(self):
        task = dict(id="tg-7", source="telegram", section="tg", priority="urgent",
                    status="planned", title="Сверить план")
        methods = []

        def upstream(method, url, body=None):
            methods.append(method)
            if method == "GET" and url == "/repos/" + plan._REPO:
                return dict(private=True, full_name=plan._REPO)
            if method == "GET":
                return self.read(method, url)
            change = json.loads(body)["variables"]["input"]
            self.assertEqual(change["expectedHeadOid"], self.sha)
            addition, = change["fileChanges"]["additions"]
            self.data = json.loads(base64.b64decode(addition["contents"]))
            self.assertEqual(self.data["tasks"][-1], task)
            self.sha = "b"*40
            self.data["tasks"][-1].update(status="blocked", question="Выбор варианта?")
            raise TimeoutError

        with patch.object(plan, "_request", side_effect=upstream):
            result = plan._publish(task, store=self.db, reviewed_plan=mission.plan_version(self.data).hex())
            self.assertIn("уже", result)
            self.assertIn("нужно решение", result)
            self.assertEqual(methods, ["GET", "GET", "POST", "GET"])
            self.assertEqual(plan.current()["tasks"][-1]["question"], "Выбор варианта?")
            self.db.close()
            self.open_db()
            for change in (dict(title="Другой вариант"), dict(priority="later"),
                           dict(source="site"), dict(section="sales")):
                result = plan._publish(dict(task, **change), store=self.db)
                self.assertIn("не совпадает", result)
                self.assertNotIn("уже есть", result)
            self.assertEqual(methods.count("POST"), 1)
            self.assertEqual(plan.current()["tasks"][-1]["status"], "blocked")
            self.assertEqual(plan.current()["tasks"][-1]["question"], "Выбор варианта?")
            self.assertEqual(len(plan.current()["tasks"]), 4)

    def test_no_legacy_plan_write_without_exact_private_repo(self):
        for result in (None, {}, dict(private=1, full_name=plan._REPO),
                       dict(private=False, full_name=plan._REPO), dict(private=True, full_name="fork/Skynet")):
            with self.subTest(result=result), patch.object(plan, "_request", return_value=result) as api:
                with self.assertRaises(ValueError):
                    plan._commit(plan._BRANCH, self.sha, b"not for publication")
                api.assert_called_once_with("GET", "/repos/" + plan._REPO)

    def test_uncertain_write_requires_fresh_matching_task(self):
        task = dict(id="tg-7", source="telegram", section="tg", priority="urgent",
                    status="planned", title="Сверить план")
        for outcome in ("absent", "unavailable", "conflict"):
            with self.subTest(outcome=outcome):
                latest = json.loads(json.dumps(self.data))
                if outcome == "conflict":
                    latest["tasks"].append(dict(task, title="Другое решение"))
                verify = OSError() if outcome == "unavailable" else latest
                with patch.object(plan, "_request", side_effect=[
                        json.loads(json.dumps(self.data)), dict(private=True, full_name=plan._REPO), TimeoutError(), verify]) as api:
                    if outcome == "conflict":
                        self.assertIn("не совпадает", plan._publish(task, store=self.db, reviewed_plan=mission.plan_version(self.data).hex()))
                    else:
                        with self.assertRaises(OSError):
                            plan._publish(task, store=self.db, reviewed_plan=mission.plan_version(self.data).hex())
                        self.assertEqual(plan.current()["tasks"], self.data["tasks"])
                    self.assertEqual([c.args[0] for c in api.call_args_list], ["GET", "GET", "POST", "GET"])

    def cache_record(self):
        return json.loads(self.db.db.execute(
            "SELECT value FROM settings WHERE key=?", (plan._CACHE,)).fetchone()[0])

    def fail_cache(self):
        self.db.db.execute("""
            CREATE TEMP TRIGGER fail_plan AFTER INSERT ON settings
            WHEN NEW.key GLOB 'owner-plan:v1:*'
            BEGIN SELECT RAISE(ABORT, 'simulated disk failure'); END
        """)

    def test_confirmed_approval_repairs_cache_offline_before_restart(self):
        previous = self.cache_record()
        self.fail_cache()
        task = dict(id="tg-9", source="telegram", section="tg", priority="urgent",
                    status="planned", title="Проверка очереди")
        self.data["reviews"] = [{"answer": "omitted-review"}]
        self.data["tasks"][2].update(status="blocked", question="omitted-question")
        methods = []

        def upstream(method, url, body=None):
            methods.append(method)
            if method == "GET" and url == "/repos/" + plan._REPO:
                return dict(private=True, full_name=plan._REPO)
            if method == "GET":
                if self.sha != previous["sha"]:
                    raise OSError
                return self.read(method, url)
            self.assertEqual(method, "POST")
            change = json.loads(body)["variables"]["input"]
            self.assertEqual(change["expectedHeadOid"], previous["sha"])
            addition, = change["fileChanges"]["additions"]
            self.data = json.loads(base64.b64decode(addition["contents"]))
            self.sha = "b"*40
            return {"data": {"createCommitOnBranch": {"commit": {"oid": self.sha}}}}

        with patch.object(plan, "_request", side_effect=upstream):
            with self.assertLogs("skynet", level="WARNING"):
                self.assertIn("добавлено", plan._publish(task, store=self.db, reviewed_plan=mission.plan_version(self.data).hex()))
            stamp = plan.current().stamp
            self.assertEqual(self.cache_record(), previous)
            self.assertEqual(plan.current()["tasks"][-1], task)
            self.refresh()  # Both disk and network are still unavailable.
            self.assertEqual(self.cache_record(), previous)
            self.db.db.execute("DROP TRIGGER fail_plan")
            self.db.set_paused(True)
            self.refresh()
            self.assertEqual(self.cache_record(), previous)
            self.db.set_paused(False)
            self.refresh()
            saved = self.cache_record()
            self.assertEqual((saved["sha"], saved["stamp"]), (self.sha, stamp))
            self.assertNotIn("omitted", str(saved))
            self.assertTrue(plan.current().cached)
            writes = self.db.db.total_changes
            self.refresh()
            self.assertEqual(self.db.db.total_changes, writes)
            self.db.close()
            self.open_db()
            self.assertIn("сохранённая копия", self.query("/agenda"))
            self.assertIn("Проверка очереди", self.query("/agenda"))
            self.assertNotIn("Прямое", self.query("/plan"))
            self.assertEqual(methods.count("POST"), 1)
        self.sha = "c"*40
        self.data["tasks"][-1]["status"] = "done"
        self.refresh()
        self.assertEqual(self.cache_record()["sha"], self.sha)
        self.assertFalse(plan.current().cached)

    def test_newer_read_supersedes_unsaved_snapshot(self):
        self.fail_cache()
        self.sha = "b"*40
        self.refresh()
        self.db.db.execute("DROP TRIGGER fail_plan")
        self.sha = "c"*40
        self.data["tasks"][2]["status"] = "done"
        self.refresh()
        with patch.object(plan, "_request", side_effect=OSError):
            self.refresh()
        self.assertEqual(self.cache_record()["sha"], self.sha)
        self.assertEqual(self.cache_record()["data"]["tasks"][2]["status"], "done")

    def test_offline_retry_preserves_newer_snapshot_from_another_connection(self):
        import sqlite3
        from datetime import datetime, timedelta
        self.fail_cache()
        self.sha = "b"*40
        self.refresh()
        self.db.db.execute("DROP TRIGGER fail_plan")
        newer = self.cache_record()
        stamp = datetime.fromisoformat(plan.current().stamp) + timedelta(microseconds=1)
        newer.update(sha="c"*40, stamp=stamp.isoformat())
        other = sqlite3.connect(self.path)
        self.addCleanup(other.close)
        with other:
            other.execute("UPDATE settings SET value=? WHERE key=?", (json.dumps(newer), plan._CACHE))
        with patch.object(plan, "_request", side_effect=OSError):
            self.refresh()
        self.assertEqual(self.cache_record(), newer)
        self.assertIsNone(plan.current().pending)

    def test_cached_data_never_used_as_write_base(self):
        with patch.object(plan, "_remote", None), patch.object(
                plan, "_request", side_effect=OSError) as request:
            plan.restore(self.db)
            self.assertIn("сохранённая копия", plan.panel())
            request.assert_not_called()
            with self.assertRaises(OSError):
                plan._publish(dict(id="tg-2"), store=self.db)
            self.assertEqual([call.args[0] for call in request.call_args_list], ["GET"])
