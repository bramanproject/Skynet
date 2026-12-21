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
