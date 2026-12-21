import hashlib
import hmac
import io
import json
import os
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from skynet_runtime import direct_chat, owner_web, web_dialogue as web
from skynet_runtime.store import Store


class PrivateDialogue(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.store = Store(root.name+"/test.db")
        self.addCleanup(self.store.close)
        self.settings = SimpleNamespace(telegram_allowed_user_ids={42},deepseek_key="dummy",
                                        funded_model_ready=False,telegram_ready=False)
        self.store.set_chat_access(42,True)
        self.msg = dict(kind="ask",id=str(uuid4()),at=int(time.time()),message="Как работает директор?")
        env = patch.dict(os.environ,SKYNET_BRIDGE="x"*48,RAILWAY_GIT_COMMIT_SHA="a"*40)
        env.start()
        self.addCleanup(env.stop)

    def call(self,path="/owner-dialogue",signature=None,session=False):
        result = []
        raw = json.dumps(self.msg).encode()
        sig = hmac.new(b"x"*48,b"owner-chat-v1\n"+raw,hashlib.sha256).hexdigest()
        req = dict(HTTP_HOST=owner_web.HOST,REQUEST_METHOD="POST",PATH_INFO=path,
                   CONTENT_TYPE="application/json",CONTENT_LENGTH=str(len(raw)),
                   HTTP_X_OWNER_SIGNATURE=sig if signature is None else signature)
        req["wsgi.input"] = io.BytesIO(raw)
        if path=="/api/owner":
            req.update(HTTP_ORIGIN=owner_web.ROOT,HTTP_X_SKYNET_FORM="owner-v1")
            if session:
                owner_web._sessions["test"]=time.monotonic()+10
                self.addCleanup(owner_web._sessions.pop,"test",None)
                req["HTTP_COOKIE"]=owner_web.COOKIE+"=test"
        body = owner_web.application(self.store,self.settings)(req,lambda s,h:result.append(s))
        return int(result[0][:3]),json.loads(body[0] or b"{}")

    def test_signed_site_and_logged_in_portal_only(self):
        self.msg.update(probe=True)
        with patch.object(direct_chat,"_request") as remote:
            self.assertEqual(self.call(signature="0"*64)[0],403)
            self.assertEqual(self.call("/api/owner")[0],401)
            self.assertTrue(self.call("/api/owner",session=True)[1]["ready"])
            self.assertTrue(self.call()[1]["ready"])
            self.store.set_chat_access(42,False)
            self.assertEqual(self.call()[1]["error"],"disabled")
            remote.assert_not_called()

    def test_context_redaction_and_budget_replay(self):
        self.msg.update(turns=[["Прошлый вопрос","Ок"],["a@example.org","Нет"]])
        with patch.object(direct_chat.http.client,"HTTPSConnection") as conn:
            response = conn.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=json.dumps({"choices":[{"finish_reason":"stop",
                "message":{"role":"assistant","content":"Проверено"}}]}).encode()
            code,answer=self.call()
            self.assertEqual(code,200)
            self.assertEqual(answer.get("answer"),"Проверено",answer)
            request=json.loads(conn.return_value.request.call_args.args[2])
            self.assertNotIn("tools",request)
            self.assertEqual(len(request["messages"]),4)
            self.assertIn("a"*12,request["messages"][0]["content"])
            self.assertNotIn("example.org",str(request))
            self.assertEqual(self.call()[1]["error"],"limit")
            self.assertEqual(conn.call_count,1)
            self.assertGreater(self.store.chat_spent_micros(self.store.today())[0],0)

    def test_no_model_on_stale_private_or_paused(self):
        with patch.object(direct_chat,"_dialogue") as model:
            for changes,err in [({"at":0},"expired"),({"turns":[[]]*4},"fields"),
                                ({"message":"password=123"},"fields")]:
                self.assertEqual(web.respond(self.store,self.settings,dict(self.msg,**changes))["error"],err)
            self.store.set_paused(True)
            self.assertEqual(self.call()[1]["error"],"disabled")
            model.assert_not_called()

    def test_late_route_answer_rejected_even_when_visible_status_is_unchanged(self):
        task = dict(id="routes-20261221", source="chat", priority="direct",
                    status="doing", title="Сверка связи", check="revision-one")
        plan = dict(tasks=[task], reviews=[], priorities={})
        def update(*args):
            task["check"] = "revision-two"
            return json.dumps({"choices":[{"finish_reason":"stop",
                "message":{"role":"assistant","content":"Первый ответ"}}]}).encode()

        with patch.object(web.owner_plan, "current", return_value=plan), \
                patch.object(direct_chat.http.client, "HTTPSConnection") as conn:
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.read.side_effect = update
            self.assertEqual(self.call(), (200, {"error":"unverified"}))
            spent = self.store.chat_spent_micros(self.store.today())
            self.assertGreater(spent[0], 0)
            self.assertEqual(self.call(), (200, {"error":"limit"}))
            self.assertEqual(conn.call_count, 1)
            self.assertEqual(spent, self.store.chat_spent_micros(self.store.today()))
            self.msg["id"] = str(uuid4())
            response.read.side_effect = None
            response.read.return_value = json.dumps({"choices":[{"finish_reason":"stop",
                "message":{"role":"assistant","content":"Новый ответ"}}]}).encode()
            self.assertEqual(self.call()[1]["answer"], "Новый ответ")
            self.assertEqual(conn.call_count, 2)
            self.assertNotIn("revision-", str(conn.return_value.request.call_args_list))

    def test_late_answer_rechecks_portal_session_and_site_signature(self):
        def logout(*args):
            with owner_web.LOCK:
                owner_web._sessions.pop("test")
            return "Поздний ответ"

        def rotate(*args):
            os.environ["SKYNET_BRIDGE"] = "y"*48
            return "Поздний ответ"

        with patch.object(direct_chat, "_dialogue", side_effect=logout):
            self.assertEqual(self.call("/api/owner", session=True), (401, {}))
        with patch.object(direct_chat, "_dialogue", side_effect=rotate):
            self.assertEqual(self.call(), (403, {}))

    def test_late_answer_checks_full_revision_and_freshness(self):
        def change_build(*args):
            os.environ["RAILWAY_GIT_COMMIT_SHA"] = "a"*12 + "b"*28
            return "Прошлая сборка"
        with patch.object(direct_chat, "_dialogue", side_effect=change_build):
            self.assertEqual(self.call(), (200, {"error":"unverified"}))
        with patch.object(direct_chat, "_dialogue", return_value="Поздний ответ"), \
                patch.object(web.time, "time", side_effect=[self.msg["at"], self.msg["at"]+121]):
            self.assertEqual(web.respond(self.store, self.settings, self.msg), {"error":"expired"})

    def test_refresh_with_same_plan_is_safe_but_new_diagnosis_is_not(self):
        plan = dict(tasks=[], reviews=[], priorities={})
        refreshed = dict(reversed(list(plan.items())))
        with patch.object(web.owner_plan, "current", side_effect=[plan, refreshed]), \
                patch.object(direct_chat, "_dialogue", return_value="Актуально"):
            self.assertEqual(self.call()[1]["answer"], "Актуально")
        state = dict(enabled=True, revision="a"*40, projects=1)
        with patch.object(web.workshop, "state", side_effect=[state, dict(state, projects=2)]), \
                patch.object(direct_chat, "_dialogue", return_value="Прошлый снимок") as model:
            self.assertEqual(self.call("/api/owner", session=True), (200, {"error":"unverified"}))
            model.assert_called_once()
