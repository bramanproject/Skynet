import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from skynet_runtime.agent import Agent
from skynet_runtime.config import Settings
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot


class Chat(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name)/"db")
        self.addCleanup(self.store.close)
        with patch.dict(os.environ, {"TELEGRAM_ALLOWED_USER_IDS":"42","TELEGRAM_BOT_TOKEN":"dummy",
                                      "DEEPSEEK_API_KEY":"synthetic-key"}, clear=True):
            self.s = Settings.from_env()
        self.bot = TelegramBot(self.s,self.store)
        self.bot.send = Mock()
        self.agent = Agent(None,self.store,self.s)
        http = patch("skynet_runtime.direct_chat.http.client.HTTPSConnection")
        self.http = http.start()
        self.addCleanup(http.stop)
        self.conn = self.http.return_value
        response = self.conn.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"choices":[{"finish_reason":"stop",
            "message":{"role":"assistant","content":"ответ"}}]}).encode()

    def send(self,text,n=1,user=42,**extra):
        self.bot._handle({"message":{"message_id":n,"from":{"id":user},
            "chat":{"type":"private","id":user},"text":text,**extra}})

    def test_local_only_even_with_chat(self):
        data = "/csv\nemail;amount\nprivate@example.test;123"
        self.send(data, user=55)
        self.bot.send.assert_not_called()
        self.send("/ai on")
        self.send(data)
        reply = self.bot.send.call_args.args[1]
        self.assertIn("Без замечаний — 1", reply)
        self.assertNotIn("private", reply)
        self.send(data.split("\n",1)[1])
        self.assertIn("Без замечаний", self.bot.send.call_args.args[1])
        self.send(data, forward_origin={})
        self.assertNotIn("Без замечаний", self.bot.send.call_args.args[1])
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()

    def test_private_conversation(self):
        self.assertFalse(self.s.funded_model_ready)
        self.send("/ai on")
        for n in (2,3):
            self.send("вопрос",n)
            job = self.store.next_job()
            result = self.agent.run_job(job)
            data = json.loads(self.conn.request.call_args.args[2])
            self.assertEqual(len(data["messages"]),2*(n-1))
            self.assertEqual(data["model"],"deepseek-flash")
            self.assertEqual({t["function"]["name"] for t in data["tools"]},
                             {"list_files","module_outline","work_status"})
            self.store.finish_job(job["id"],result,job["lease_generation"],{42})
            self.bot.deliver_one()
            self.bot.send.assert_called_with(42,"ответ")
        self.assertEqual(self.store.status()["calls_today"],2)

    def tool_reply(self,*names):
        calls = [{"type":"function","id":f"id_{i}","function":{"name":name,"arguments":json.dumps(args)}}
                 for i,(name,args) in enumerate(names)]
        return json.dumps({"choices":[{"finish_reason":"tool_calls",
            "message":{"role":"assistant","content":None,"tool_calls":calls}}],
            "usage":{"prompt_tokens":700,"completion_tokens":100}}).encode()

    def test_gemini_reproduction_and_native_tools(self):
        self.send("/ai on")
        self.send("Ты видишь свой код?",2)
        job = self.store.next_job()
        self.assertEqual(job["kind"],"deepseek_chat")
        r = self.conn.getresponse.return_value
        final = json.loads(r.read.return_value)
        final["usage"] = {"prompt_tokens":800,"completion_tokens":100}
        r.read.side_effect = [self.tool_reply(("list_files",{}),("module_outline",{"filename":"agent.py"}),
                                             ("work_status",{})),json.dumps(final).encode()]
        result = self.agent.run_job(job)
        self.assertIn("список модулей",result)
        self.assertTrue(result.endswith("ответ"))
        self.assertEqual(self.conn.request.call_count,2)
        first,second = [json.loads(call.args[2]) for call in self.conn.request.call_args_list]
        self.assertIn("agent.py",first["messages"][0]["content"])
        self.assertNotIn("tools",second)
        rows = second["messages"][-3:]
        self.assertEqual([m["role"] for m in rows],["tool"]*3)
        self.assertEqual([m["tool_call_id"] for m in rows],["id_0","id_1","id_2"])
        self.assertIn("Agent.run_job",rows[1]["content"])
        self.assertIn("Мастерская",rows[2]["content"])
        for hidden in ("synthetic-key","def run_job","SYSTEM_PROMPT"):
            self.assertNotIn(hidden,str(second))
        self.store.finish_job(job["id"],result,job["lease_generation"],{42})
        self.assertAlmostEqual(self.store.dialogue_metrics(42)[0]["estimated_usd"],.00069)
        self.bot.deliver_one()
        self.bot.send.assert_called_with(42,result)

    def test_untrusted_call_and_traversal(self):
        self.send("/ai on")
        self.send("Проверь задачу",2)
        r = self.conn.getresponse.return_value
        r.read.side_effect = [self.tool_reply(("update_github_file",{}))]
        job = self.store.next_job()
        with self.assertRaises(RuntimeError):
            self.agent.run_job(job)
        self.store.fail_job(job["id"],"refused",job["lease_generation"])
        self.conn.request.assert_called_once()
        self.send("Посмотри файл",3)
        r.read.side_effect = [self.tool_reply(("module_outline",{"filename":"../.env"})),r.read.return_value]
        self.agent.run_job(self.store.next_job())
        self.assertIn("отклонён",json.loads(self.conn.request.call_args.args[2])["messages"][-1]["content"])

    def test_tool_limit_and_pause(self):
        self.send("/ai on")
        self.send("Дай сводку",2)
        r = self.conn.getresponse.return_value
        r.read.side_effect = [self.tool_reply(("work_status",{}))]*2
        job = self.store.next_job()
        with self.assertRaises(RuntimeError):
            self.agent.run_job(job)
        self.store.fail_job(job["id"],"limit",job["lease_generation"])
        self.assertEqual(self.conn.request.call_count,2)
        def halt(*_):
            self.store.set_paused(True)
            return self.tool_reply(("work_status",{}))
        self.send("Новый вопрос",3)
        r.read.side_effect = halt
        with self.assertRaises(RuntimeError):
            self.agent.run_job(self.store.next_job())
        self.assertEqual(self.conn.request.call_count,3)

    def test_offline_fallback(self):
        self.send("/ai on")
        self.send("Что в файле agent.py?",2)
        self.conn.getresponse.return_value.status = 503
        answer = self.agent.run_job(self.store.next_job())
        self.assertIn("Ответ модели недоступен",answer)
        self.assertIn("Agent.run_job",answer)

    def test_build_restart_stop_and_owner_delivery(self):
        from skynet_runtime import workshop
        self.send("Строй Скайнет",1,user=99)
        self.send("Строй Скайнет",2,forward_origin={})
        self.assertFalse(workshop.state(self.store,42))
        self.send("Строй Скайнет!",3)
        self.assertIn("HTML собран",self.bot.send.call_args.args[1])
        self.send("Строй Скайнет!",3)
        self.send("Строй Скайнет!",4)
        reopened = Store(self.store.path)
        self.addCleanup(reopened.close)
        workshop.tick(reopened,self.s,42)
        self.assertEqual(workshop.state(reopened,42)["builds"],1)
        self.assertIn(b"Linevia",workshop.product(reopened,42))
        with patch("urllib.request.urlopen") as post:
            post.return_value.__enter__.return_value.read.return_value=b'{"ok":true}'
            self.send("Пришли продукт",5,user=99)
            self.send("Пришли продукт",6)
            post.assert_called_once()
            req = post.call_args.args[0]
            self.assertTrue(req.full_url.endswith("/sendDocument"))
            self.assertIn(b'filename="Linevia.html"',req.data)
            self.assertNotIn(b"synthetic-key",req.data)
        self.send("Останови мастерскую",7)
        self.send("Строй Скайнет!",3)
        self.assertFalse(workshop.state(reopened,42)["enabled"])
        self.http.assert_not_called()

    def test_recover_local_assembly_after_error(self):
        from skynet_runtime import workshop
        self.send("поставь на паузу",1)
        self.send("Строй Skynet",2)
        self.assertIsNone(workshop.product(self.store,42))
        self.send("возобнови работу",3)
        with patch.object(workshop,"_render",side_effect=OSError):
            workshop.tick(self.store,self.s,42)
        self.assertIn("Ошибка",workshop.status(self.store,42))
        workshop.tick(self.store,self.s,42)
        self.assertTrue(workshop.product(self.store,42))
        self.http.assert_not_called()

    def test_owner_and_secret_checks(self):
        self.send("/ai on",user=17)
        self.send("/ai on",forward_origin={})
        self.send("вопрос")
        self.assertFalse(self.store.chat_access(42))
        self.send("/ai on")
        self.send("sk-"+"a"*32,2)
        self.send("статус",3)
        self.send("вопрос",4,user=17)
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()

    def test_off_before_dispatch(self):
        self.send("/ai on")
        self.send("test",2)
        self.send("/ai off",3)
        with self.assertRaises(RuntimeError):
            self.agent.run_job(self.store.next_job())
        self.http.assert_not_called()

    def test_no_retry_or_redirect(self):
        self.send("/ai on")
        self.send("test",2)
        self.conn.getresponse.return_value.status = 307
        job = self.store.next_job()
        for _ in range(2):
            with self.assertRaises(RuntimeError):
                self.agent.run_job(job)
        self.conn.request.assert_called_once()
        self.assertEqual(self.store.status()["calls_today"],1)

    def test_expiry_and_budget(self):
        with patch.object(self.store,"now",return_value="2026-12-01T12:00:00+00:00"):
            self.send("/ai on")
        for i in range(1,11):
            with patch.object(self.store,"now",return_value=f"2026-12-{i:02}T13:00:00+00:00"):
                self.assertTrue(self.store.reserve_direct_chat(42,i,100000))
                self.assertFalse(self.store.reserve_direct_chat(42,100,1))
        with patch.object(self.store,"now",return_value="2026-12-21T12:00:00+00:00"):
            self.assertFalse(self.store.reserve_direct_chat(42,101,1))
        with patch.object(self.store,"now",return_value="2026-12-31T12:00:00+00:00"):
            self.send("/ai on")
            self.assertFalse(self.store.chat_access(42))

    def test_local_review_without_key_and_no_spending(self):
        from dataclasses import replace
        from datetime import datetime, timezone
        from skynet_runtime.director import daily_review, review
        settings = replace(self.s, deepseek_key="")
        now = datetime.now(timezone.utc)
        with self.assertRaises(PermissionError):
            review(self.store,settings,17,now)
        with patch.object(self.store,"save_review",wraps=self.store.save_review) as save:
            daily_review(self.store,settings,now)
            daily_review(self.store,settings,now)
            save.assert_called_once()
        self.assertIn("нет активных источников",review(self.store,settings,42,now))
        self.store.save_notice(42,"22","https://www.fl.ru/projects/22/demo.html","unverified")
        self.bot.s = settings
        self.send("Какой план?")
        self.assertIn("Сверить пересланные",self.bot.send.call_args.args[1])
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()

    def test_order_review_uses_ranked_local_cards(self):
        from datetime import datetime, timezone
        from skynet_runtime.director import review
        cards = [{"id":"123","topics":["CRM"],"status":"assigned"},
                 {"id":"234","topics":["API"],"status":"candidate"}]
        with patch("skynet_runtime.director.current_shortlist",return_value=("today",cards)):
            report = review(self.store,self.s,42,datetime.now(timezone.utc))
        self.assertIn("№234",report)
        self.assertNotIn("№123",report)
        self.http.assert_not_called()

    def test_persistent_off(self):
        self.store.set_chat_access(42, True)
        self.assertTrue(self.store.chat_access(42))
        self.assertFalse(self.store.chat_access(41))
        self.send("/AI OFF")
        reopened = Store(self.store.path)
        self.addCleanup(reopened.close)
        self.assertFalse(reopened.chat_access(42))
        self.http.assert_not_called()

    def test_only_counts_in_context(self):
        self.send("/ai on")
        self.store.save_notice(42,"22","https://www.fl.ru/projects/22/private.html","unverified")
        self.store.save_notice(44,"33","https://www.fl.ru/projects/33/other.html","manual")
        self.send("План продаж на сегодня",2)
        self.agent.run_job(self.store.next_job())
        body = json.loads(self.conn.request.call_args.args[2])
        context = body["messages"][0]["content"]
        self.assertIn("сохранено 1",context)
        for hidden in ("private.html", "other.html","synthetic-key"):
            self.assertNotIn(hidden,context)

    def test_peak_cost_only_on_success(self):
        self.send("/ai on")
        self.send("Привет",2)
        job = self.store.next_job()
        r = self.conn.getresponse.return_value
        data = json.loads(r.read.return_value)
        data["usage"] = {"prompt_tokens":700,"completion_tokens":100}
        r.read.return_value = json.dumps(data).encode()
        self.assertEqual(self.agent.run_job(job),"ответ")
        self.assertEqual(self.store.chat_spent_micros(self.store.today()),(330,330))
        self.store.settle_chat(job["id"],1,1)
        self.assertEqual(self.store.chat_spent_micros(self.store.today()),(330,330))
        self.assertFalse(self.store.reserve_direct_chat(42,job["id"],100))

    def test_contacts_stay_local(self):
        self.send("/ai on")
        self.send("Спроси demo@example.test",2)
        self.send("Телефон +7 555 123-45-67",3)
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()


class CRMWorker(unittest.TestCase):
    def test_demo(self):
        from skynet_runtime.crm_worker import process
        out = process("demo")
        self.assertIn("Проверить — 4", out)
        for row in ["формат адреса — 2", "Нет суммы — 4", "Повтор адреса — 3, 7"]:
            self.assertIn(row, out)
        self.assertNotIn("@", out)

    def test_multiple_flags_one_record(self):
        from skynet_runtime.crm_worker import process
        out = process("email;amount\n;0\na@example.test;123,50")
        self.assertIn("Проверить — 1", out)
        self.assertIn("Нет адреса — 1", out)
        self.assertIn("Проверь сумму — 1", out)

    def test_invalid_format(self):
        from skynet_runtime.crm_worker import process, HELP
        for text in ("", "x"*4001, "email;amount\n\"broken", "email;amount\n", "abc"):
            self.assertEqual(process(text), HELP)
