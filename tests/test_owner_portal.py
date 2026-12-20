import io
import json
import sqlite3
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlencode
from skynet_runtime import owner_web as web, owner_cycle as cycle
from skynet_runtime.store import Store


class Portal(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=Store(tmp.name+"/db")
        self.addCleanup(self.store.close)
        env=patch.dict(os.environ,SKYNET_BRIDGE="b"*48,SKYNET_MAP_TOKEN="t"*48)
        env.start()
        self.addCleanup(env.stop)
        web._sessions.clear()
        web._attempts.clear()
        web._setup=None
        self.app=web.application(self.store)

    def call(self,path="/",form=None,cookie="",origin=web.ROOT):
        reply=[]
        raw=urlencode(form or {}).encode()
        env=dict(HTTP_HOST=web.HOST,PATH_INFO=path,HTTP_COOKIE=cookie,HTTP_ORIGIN=origin,
                 CONTENT_TYPE="application/x-www-form-urlencoded",CONTENT_LENGTH=str(len(raw)),
                 REQUEST_METHOD="GET" if form is None else "POST")
        env["wsgi.input"]=io.BytesIO(raw)
        body=self.app(env,lambda s,h:reply.extend([int(s.split()[0]),dict(h)]))
        return reply[0],reply[1],body[0]

    def test_one_time_reset_session_logout_and_origin(self):
        self.assertEqual(self.call("/api/owner")[0],401)
        self.assertEqual(self.call("/feed.js")[0],401)
        data=dict(login="kirtan",password="long synthetic passphrase")
        self.assertEqual(self.call("/login",data)[0],401)
        code=web.setup_code().splitlines()[4]
        setup=dict(data,code=code)
        self.assertEqual(self.call("/setup",setup,origin="https://other.invalid")[0],403)
        status,headers,_=self.call("/setup",setup)
        self.assertEqual(status,303)
        cookie=headers["Set-Cookie"].split(";")[0]
        self.assertIn("Secure; HttpOnly; SameSite=Strict",headers["Set-Cookie"])
        self.assertEqual(self.call("/setup",setup)[0],401)
        with patch.object(web,"upstream",return_value=(200,"text/html",b"<header></header>inbox.js")):
            self.assertIn(b"/logout",self.call(cookie=cookie)[2])
            self.assertEqual(self.call("/other",cookie=cookie)[0],404)
            self.assertEqual(self.call("/logout",{},cookie)[0],303)
            self.assertEqual(self.call("/api/owner",cookie=cookie)[0],401)
        self.assertEqual(self.call("/login",data)[0],303)
        self.assertEqual(self.call("/login",dict(data,password="wrong password!!"))[0],401)
        self.assertNotIn(data["password"],self.store.db.execute("SELECT value FROM settings WHERE key='web-password:v1'").fetchone()[0])

    def test_wrong_code_and_expiry(self):
        web.setup_code()
        self.assertIsNone(web.authenticate(self.store,"kirtan","abcdefghijklmnop","wrong"))
        with patch.object(web.time,"monotonic",return_value=10**12):
            self.assertIsNone(web.authenticate(self.store,"kirtan","abcdefghijklmnop","wrong"))

    def test_deferred_delivery_and_pause(self):
        s=SimpleNamespace(telegram_allowed_user_ids={1})
        self.store.set_paused(True)
        with patch.object(cycle,"api") as mock:
            for _ in range(2):
                self.assertIn("очередь",cycle.telegram(self.store,s,"/report сервер",22))
            cycle.step(self.store)
            mock.assert_not_called()
            self.store.set_paused(False)
            mock.side_effect=TimeoutError
            cycle.flush(self.store)
            self.assertEqual(mock.call_count,1)
            mock.side_effect=None
            cycle.flush(self.store)
            cycle.flush(self.store)
            self.assertEqual(mock.call_count,2)
            self.assertEqual(mock.call_args.args[0]["id"],"telegram-22")

    def reopen(self):
        path = self.store.path
        self.store.close()
        self.store = Store(path)
        self.addCleanup(self.store.close)

    def pending(self):
        return dict(self.store.db.execute(
            "SELECT key,value FROM settings WHERE key GLOB 'map-outbox:*' ORDER BY rowid"))

    def test_lost_ack_batch_does_not_block_next_question_after_restart(self):
        settings = SimpleNamespace(telegram_allowed_user_ids={1})
        for mid in range(1, 21):
            cycle.telegram(self.store, settings, "/report сервер", mid)
        cycle.put(self.store, "q1", "question", "Выбор", "Какой вариант?")
        original = self.pending()
        received = {}

        def upstream(path, raw):
            item = json.loads(raw)
            uid = item["id"]
            received.setdefault(uid, []).append(raw)
            if uid != "q1" and len(received[uid]) == 1:
                raise TimeoutError
            return 200, "application/json", json.dumps({"id": uid})

        with patch.object(web, "upstream", side_effect=upstream) as send:
            with self.assertLogs("skynet", level="WARNING"):
                cycle.flush(self.store)
            self.assertEqual(send.call_count, 20)
            self.reopen()
            self.assertEqual(self.pending(), original)
            cycle.telegram(self.store, settings, "/report сервер", 1)
            cycle.flush(self.store)
            self.assertIn("q1", received)
            self.assertEqual(send.call_count, 40)
            self.assertEqual(len(self.pending()), 1)
            cycle.flush(self.store)
            cycle.flush(self.store)
            self.assertEqual(send.call_count, 41)
            self.assertFalse(self.pending())
            self.assertEqual(len(received), 21)
            for uid, copies in received.items():
                self.assertEqual(len(copies), 1 if uid == "q1" else 2)
                self.assertEqual(len(set(copies)), 1)

    def test_pause_and_replacement_during_failed_send(self):
        for mid in range(21):
            cycle.put(self.store, str(mid), "request", "Тема", "План")
        before = self.pending()
        key = cycle.PREFIX + "0"
        updated = json.loads(before[key])
        updated["body"] = "Очередь"
        before[key] = json.dumps(updated)

        def replace_and_pause(item):
            with self.store.db:
                self.store.db.execute("UPDATE settings SET value=? WHERE key=?", (before[key], key))
            self.store.set_paused(True)
            raise TimeoutError

        with patch.object(cycle, "api", side_effect=replace_and_pause) as send, self.assertLogs("skynet"):
            cycle.flush(self.store)
            send.assert_called_once()
        self.assertEqual(list(self.pending().items()), list(before.items()))

    def test_failed_retry_rotation_rolls_back_entire_batch(self):
        for mid in range(21):
            cycle.put(self.store, str(mid), "request", "Тема", "План")
        before = list(self.pending().items())
        self.store.db.execute("""
            CREATE TEMP TRIGGER refuse_retry BEFORE INSERT ON settings
            WHEN NEW.key='map-outbox:5' BEGIN SELECT RAISE(ABORT, 'disk error'); END""")
        with patch.object(cycle, "api", side_effect=TimeoutError), self.assertLogs("skynet"):
            with self.assertRaises(sqlite3.IntegrityError):
                cycle.flush(self.store)
        self.reopen()
        self.assertEqual(list(self.pending().items()), before)

    def test_only_exact_queries_can_invoke_local_checks(self):
        req=lambda key:dict(id=key,source="Карта",subject=key,body=key)
        with patch.object(cycle,"api",return_value={"requests":[req("очередь"),req("выполни код")]}) as call, patch.object(cycle,"installed_revision",return_value=""):
            cycle.step(self.store)
            self.assertEqual(call.call_count,2)
            self.assertEqual(call.call_args.args[0]["id"],"очередь")

    def test_setup_only_for_single_owner(self):
        self.assertIsNone(cycle.telegram(self.store,SimpleNamespace(telegram_allowed_user_ids={1,2}),"/web",1))
