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

    def test_live_questions_and_local_controls(self):
        from skynet_runtime import workshop
        self.send("/ai on")
        for n,question in enumerate(("Как дела?", "Почему нет заказов?", "Что ты сделал?",
                "Какой план?", "Чему ты научился?", "Поставь на паузу?", "Строй Скайнет?"),2):
            self.send(question,n)
            job = self.store.next_job()
            self.assertEqual(job["kind"],"deepseek_chat")
            self.assertEqual(job["payload"]["text"],question)
            answer = self.agent.run_job(job)
            self.assertEqual(answer,"ответ")
            if n==3:
                body = json.loads(self.conn.request.call_args.args[2])
                self.assertIn("Мастерская",body["messages"][0]["content"])
                self.assertIn("24 ч",body["messages"][0]["content"])
                self.assertIn("Как дела?",str(body))
            self.store.finish_job(job["id"],answer,job["lease_generation"])
        self.assertFalse(self.store.is_paused())
        self.assertFalse(workshop.state(self.store,42))
        self.send("/status",20)
        self.send("Поставь на паузу",21)
        self.assertTrue(self.store.is_paused())
        self.send("Сними паузу",22)
        self.assertFalse(self.store.is_paused())
        self.assertIsNone(self.store.next_job())
        self.assertEqual(self.conn.request.call_count,7)

    def test_dialogue_adapts_without_charging_retries(self):
        from skynet_runtime.direct_chat import _route, _route_key
        self.send("/ai on")
        response = self.conn.getresponse.return_value
        good = response.read.return_value
        broken = good.replace(b'"content": "',b'"content": "<||DSML||invoke> ')
        response.read.side_effect = [broken,broken,good,good,good,good,good]
        for n,enabled in enumerate((True,True,False,True,False,False,True),2):
            self.send("Что в agent.py?" if n==5 else "Как дела?",n)
            job = self.store.next_job()
            answer = self.agent.run_job(job)
            self.assertNotIn("DSML",answer)
            body = json.loads(self.conn.request.call_args.args[2])
            self.assertEqual("tools" in body,enabled)
            self.store.finish_job(job["id"],answer,job["lease_generation"])
        self.assertEqual(self.conn.request.call_count,7)
        self.assertEqual(_route(self.store,_route_key(42,"chat"))["recoveries"],3)
        self.assertEqual(_route(self.store,_route_key(43,"chat"))["recoveries"],0)

    def test_skill_auto_promotion_restart_and_stop(self):
        from skynet_runtime import workshop
        text = "Сумма\tПочта\n10\ta@example.test\n0\tA@example.test"
        self.send("/ai on")
        self.send("Строй Скайнет",2)
        data = workshop.state(self.store,42)["skill"]
        self.assertEqual((data["action"],data["baseline"],data["passed"]),("promote",8,15))
        self.send(text,3)
        self.assertIn("Повтор адреса — 1, 2",self.bot.send.call_args.args[1])
        self.assertNotIn("@",self.bot.send.call_args.args[1])
        self.send("/csv email,amount\na@example.test,5",4)
        self.assertIn("Без замечаний — 1",self.bot.send.call_args.args[1])
        other = Store(self.store.path)
        self.addCleanup(other.close)
        with patch("skynet_runtime.skill_cycle.score",side_effect=AssertionError("duplicate")):
            workshop.tick(other,self.s,42)
        self.assertEqual(workshop.state(other,42)["skill"],data)
        self.send("Останови мастерскую",5)
        self.send(text,6)
        self.assertNotIn("Повтор адреса",self.bot.send.call_args.args[1])
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()

    def test_held_out_regression_auto_rollback(self):
        from skynet_runtime import skill_cycle as cycle
        from datetime import datetime, timedelta, timezone
        now = datetime.now(timezone.utc)
        first = cycle.advance({},now)
        original = cycle.normalize
        def damaged(raw,p):
            if p and b"\t" in raw:
                raise ValueError
            return original(raw,p)
        with patch.object(cycle,"normalize",side_effect=damaged):
            second = cycle.advance(first,now+timedelta(days=1))
            self.assertEqual(second["action"],"rollback")
            self.assertEqual(cycle.active(second),0)
            self.assertEqual(cycle.advance({},now)["action"],"reject")
        recovered = cycle.advance(second,now+timedelta(days=2))
        self.assertEqual(cycle.active(recovered),7)
        self.assertEqual(len(recovered["history"]),3)
        self.assertNotIn("@",json.dumps(recovered))

    def test_invalid_skill_input_and_scoped_pause(self):
        from skynet_runtime import skill_cycle as cycle, workshop
        from skynet_runtime.crm_worker import process, HELP
        for raw in ("email;amount;phone\na;2;3","почта;почта\na;2","email,amount\n1,2,3"):
            self.assertEqual(process(raw,profile=7),HELP)
        self.store.set_paused(True)
        with patch.object(cycle,"advance") as advance:
            workshop.tick(self.store,self.s,42)
            advance.assert_not_called()
        self.assertEqual(cycle.active({"profile":7}),0)

    def test_raw_protocol_falls_back_to_installed_dispatch(self):
        self.send("/ai on")
        self.send("Объясни, как работает Agent.run_job в agent.py",2)
        response = self.conn.getresponse.return_value
        data = json.loads(response.read.return_value)
        data["choices"][0]["message"]["content"] = '< | | DSML | | invoke name="read_file">private'
        response.read.return_value = json.dumps(data).encode()
        with patch("skynet_runtime.direct_chat._tool") as tool:
            answer = self.agent.run_job(self.store.next_job())
            tool.assert_not_called()
        self.assertIn("deepseek_chat → direct_chat.ask",answer)
        self.assertNotIn("DSML",answer)
        self.assertNotIn("private",answer)
        self.assertEqual(self.conn.request.call_count,1)
        prompt = json.loads(self.conn.request.call_args.args[2])["messages"][0]["content"]
        self.assertIn("def run_job",prompt)

    def test_protocol_blocked_before_chunking_and_history(self):
        from skynet_runtime.director_core import safe_reply
        for raw in ("<｜DSML｜parameter>", "</ | | D\u200bSML | | calls>",'<invoke name="read_file">'):
            self.assertNotIn("hidden",safe_reply(raw+"hidden"))
        self.send("/ai on")
        self.send("первый вопрос",2)
        job = self.store.next_job()
        raw = "x"*1799+"<｜DSML｜calls>hidden"
        self.store.finish_job(job["id"],raw,job["lease_generation"],{42})
        self.bot.deliver_one()
        self.assertIn("разметку",self.bot.send.call_args.args[1])
        self.assertFalse(self.bot.deliver_one())
        self.send("второй вопрос",3)
        self.agent.run_job(self.store.next_job())
        self.assertNotIn("hidden",self.conn.request.call_args.args[2].decode())

    def test_dynamic_branches_owner_only(self):
        with patch.dict(os.environ,{"SKYNET_GITHUB_TOKEN":"dummy-access","RAILWAY_GIT_COMMIT_SHA":"a"*40}):
            self.send("Покажи ветки GitHub",user=7)
            self.send("Покажи ветки GitHub",forward_origin={})
            self.http.assert_not_called()
            r = self.conn.getresponse.return_value
            r.read.return_value = json.dumps([{"name":"work","commit":{"sha":"a"*40}}]).encode()
            for n,q in enumerate(("А сейчас видишь что на гитхабе?","То есть ты видишь все 4 ветки на гитхабе?"),3):
                self.send(q,n)
                reply = self.bot.send.call_args.args[1]
                self.assertIn("веток — 1",reply)
                self.assertIn("установлена эта версия",reply)
                self.assertNotIn("dummy-access",reply)
                self.assertEqual(self.conn.request.call_args.args,("GET","/repos/bramanproject/Skynet/branches?per_page=100"))
            self.assertEqual(self.conn.request.call_count,2)

    def test_branch_errors_do_not_leak_or_follow_redirects(self):
        from skynet_runtime.release import branch_report
        with patch.dict(os.environ,{"SKYNET_GITHUB_TOKEN":"dummy-access"}):
            r = self.conn.getresponse.return_value
            r.status = 302
            self.assertIn("302",branch_report())
            r.read.assert_not_called()
            r.status = 200
            r.read.return_value = b'[{"name":"hidden\\n/run","commit":{"sha":"bad"}}]'
            self.assertIn("Не удалось",branch_report())
            r.read.return_value = b" "*131073
            self.assertIn("Не удалось",branch_report())
            self.assertEqual(self.conn.request.call_count,3)

    def test_complex_code_question_not_swallowed(self):
        self.send("/ai on")
        self.send("Видишь что на GitHub и как это связано с планом развития?",2)
        self.assertEqual(self.store.next_job()["kind"],"deepseek_chat")
        self.http.assert_not_called()

    def test_dashboard_isolated_from_product(self):
        from skynet_runtime.workshop import desktop, desktop_page
        self.store.add_usage("fake",1,1,0.002)
        page = desktop(self.store,self.s,42).decode()
        self.assertIn("$0.002000",page)
        self.assertIn("причины отсева",page)
        self.assertNotIn('id="demo"',page)
        self.assertNotIn("<img",desktop_page("date",1,2,3,"<img>","x").decode())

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
                             {"list_files","module_outline","work_status","read_file","audit_sources"})
            self.store.finish_job(job["id"],result,job["lease_generation"],{42})
            self.bot.deliver_one()
            self.bot.send.assert_called_with(42,"ответ",review_job=job["id"])
        self.assertEqual(self.store.status()["calls_today"],2)

    def tool_reply(self,*names):
        calls = [{"type":"function","id":f"id_{i}","function":{"name":name,"arguments":json.dumps(args)}}
                 for i,(name,args) in enumerate(names)]
        return json.dumps({"choices":[{"finish_reason":"tool_calls",
            "message":{"role":"assistant","content":None,"tool_calls":calls}}],
            "usage":{"prompt_tokens":700,"completion_tokens":100}}).encode()

    def enable_audit_feeds(self):
        from dataclasses import replace
        self.s = replace(self.s, project_feed=True, extra_feeds=("dev", "wl", "contract"))
        self.bot.s = self.agent.settings = self.s
        self.store.update_market(lambda state: state.update(
            status="blocked", blocked=True, reason="hidden-data") or True, "dev")

    def test_audit_owner_task_without_model_tool_selection(self):
        self.enable_audit_feeds()
        self.send("/ai on")
        self.send("Задача: Проверь источники и объясни, почему нет заказов", 2)
        self.assertIsNone(self.store.next_job())
        self.send("Срочно", 3)
        job = self.store.next_job()
        with patch("skynet_runtime.market.fetch_https", side_effect=AssertionError):
            result = self.agent.run_job(job)
        self.assertIn(f"задача #{job['id']}", result)
        self.assertIn("15/15", result)
        self.assertIn("доступ остановлен", result)
        self.assertTrue(result.endswith("ответ"))
        self.assertEqual(self.conn.request.call_count, 1)
        system = json.loads(self.conn.request.call_args.args[2])["messages"][0]["content"]
        self.assertIn("15/15", system)
        self.assertNotIn("hidden-data", system)
        self.store.finish_job(job["id"], result, job["lease_generation"], {42})
        self.bot.deliver_one()
        self.bot.send.assert_called_with(42, result,review_job=job["id"])
        self.assertIsNone(self.store.next_job())

    def test_owner_analysis_survives_long_receipt(self):
        self.send("/ai on")
        self.send("Задача: Проверь источники", 2)
        self.send("Обычно", 3)
        job = self.store.next_job()
        answer = "Разбор " + "а"*4000 + " итог"
        self.conn.getresponse.return_value.read.return_value = json.dumps({"choices":[{
            "finish_reason":"stop", "message":{"role":"assistant","content":answer}}]}).encode()
        with patch("skynet_runtime.source_audit.run", return_value="Диагностика " + "я"*12500):
            result = self.agent.run_job(job)
        self.assertTrue(result.startswith(f"Разбор поручения #{job['id']} · обычно"))
        self.assertIn(f"/approve {job['id']} ", result)
        self.assertIn("Диагностика", result)
        self.assertIn("[диагностика сокращена]", result)
        self.assertTrue(result.endswith("\n\n"+answer))
        self.assertLessEqual(len(result), 12000)

    def test_owner_approval_after_restart_conflict_and_redelivery(self):
        import base64
        from skynet_runtime import owner_plan as plan
        self.enable_audit_feeds()
        self.send("/ai on")
        self.send("Задача: Проверь источники для учебного проекта", 2)
        self.send("Срочно", 3)
        job = self.store.next_job()
        repo = {"sha":"a"*40, "plan":dict(priorities={"desk":"long"}, reviews=[], tasks=[])}
        with patch.object(plan, "_remote", repo["plan"]):
            result = self.agent.run_job(job)
        self.assertIn("15/15", result)
        self.assertTrue(self.store.finish_job(job["id"], result, job["lease_generation"], {42}))
        self.assertEqual(self.conn.request.call_count, 1)
        self.store.close()
        self.store = Store(self.store.path)
        self.addCleanup(self.store.close)
        self.bot.store = self.store
        cmd = f"/approve {job['id']} Проверка поиска"
        attempts = []

        def request(method, url, body=None):
            if method == "GET":
                if url == "/repos/" + plan._REPO:
                    return dict(private=True, full_name=plan._REPO)
                self.assertTrue(url.endswith("?ref="+repo["sha"]))
                return json.loads(json.dumps(repo["plan"]))
            self.assertEqual((method, url), ("POST", "/graphql"))
            change = json.loads(body)["variables"]["input"]
            self.assertEqual(change["expectedHeadOid"], repo["sha"])
            addition, = change["fileChanges"]["additions"]
            self.assertEqual(addition["path"], plan.PATH)
            data = json.loads(base64.b64decode(addition["contents"]))
            attempts.append(repo["sha"])
            if len(attempts) == 1:
                repo["sha"] = "b"*40
                # Unrelated commit, identical plan despite JSON key order.
                repo["plan"] = dict(reversed(list(repo["plan"].items())))
                return {"errors":[{"message":"conflict"}]}
            repo.update(sha="c"*40, plan=data)
            return {"data":{"createCommitOnBranch":{"commit":{"oid":repo["sha"]}}}}

        with patch.object(plan, "enabled", return_value=True), patch.object(plan, "_remote", None), \
                patch("skynet_runtime.release._fetch_head", side_effect=lambda: ("read", repo["sha"])), \
                patch.object(plan, "_request", request):
            self.send(cmd, 4)
            self.assertIn("не подтверждена", self.bot.send.call_args.args[1])
            self.assertIsNone(plan._remote)
            self.assertEqual(repo["plan"]["tasks"], [])
            self.send(cmd, 5)
            self.assertIn("добавлено", self.bot.send.call_args.args[1])
            self.send(cmd, 5)
            self.assertIn("уже", self.bot.send.call_args.args[1])
            self.assertEqual(attempts, ["a"*40, "b"*40])
            self.assertEqual(plan.current()["priorities"], {"desk":"long"})
            task, = plan.current()["tasks"]
            self.assertEqual(task, dict(id=f"tg-{job['id']}", source="telegram", section="tg",
                                        title="Проверка поиска", priority="urgent", status="planned"))

    def test_approval_rechecks_pause_and_chat_after_remote_read(self):
        from skynet_runtime import owner_plan as plan

        self.send("/ai on")
        self.send("Задача: Проверить макет", 2)
        self.send("Обычно", 3)
        job = self.store.next_job()
        original = dict(priorities={}, reviews=[], tasks=[])
        other = Store(self.store.path)
        self.addCleanup(other.close)
        cmd = f"/approve {job['id']} Проверка макета"

        def remote_read():
            if change == "pause":
                other.set_paused(True)
            elif change == "off":
                other.set_chat_access(42, False)
            return "a" * 40, dict(original, tasks=[])

        with patch.object(plan, "_remote", original):
            result = self.agent.run_job(job)
            self.assertTrue(self.store.finish_job(job["id"], result, job["lease_generation"], {42}))
            with patch.object(plan, "enabled", return_value=True), patch.object(
                    plan, "_read", side_effect=remote_read) as read, patch.object(plan, "_request") as post:
                post.side_effect = [dict(private=True, full_name=plan._REPO),
                                    {"data": {"createCommitOnBranch": {"commit": {"oid": "b" * 40}}}}]
                for change in ("pause", "off"):
                    with self.subTest(change=change):
                        reply = plan.handle(self.store, self.s, 42, cmd)
                        self.assertIn("Запись не запрошена", reply)
                        post.assert_not_called()
                        self.assertEqual(plan.current()["tasks"], [])
                        other.set_paused(False)
                        other.set_chat_access(42, True)
                change = "none"
                self.assertIn("добавлено", plan.handle(self.store, self.s, 42, cmd))
                self.assertEqual(read.call_count, 3)
                self.assertEqual([c.args[:2] for c in post.call_args_list],
                                 [("GET", "/repos/" + plan._REPO), ("POST", "/graphql")])
                self.assertEqual(json.loads(post.call_args.args[2])["variables"]["input"]["expectedHeadOid"],
                                 "a" * 40)
                self.assertEqual(self.conn.request.call_count, 1)

    def test_approve_after_restart_checks_hidden_changes_before_post(self):
        from skynet_runtime import owner_plan as plan, mission
        self.send("/ai on")
        self.send("Задача: Проверить макет", 2)
        self.send("Обычно", 3)
        job = self.store.next_job()
        original = dict(priorities={}, reviews=[], tasks=[
            dict(id="site-1", source="site", priority="normal", status="doing",
                 title="Макет", check="private-old")])
        with patch.object(plan, "_remote", original):
            result = self.agent.run_job(job)
        self.assertIn("/approve", result)
        self.assertTrue(self.store.finish_job(job["id"], result, job["lease_generation"], {42}))
        self.store.close()
        self.store = Store(self.store.path)
        self.addCleanup(self.store.close)
        self.bot.store = self.store
        version = mission.plan_version(original).hex()
        payload, reply = self.store.db.execute("SELECT payload,result FROM jobs WHERE id=?", (job["id"],)).fetchone()
        self.assertEqual(json.loads(payload)["reviewed_plan"], version)
        self.assertNotIn("private-", payload)
        self.assertNotIn(version, reply + self.conn.request.call_args.args[2].decode())
        latest = json.loads(json.dumps(original))
        latest["tasks"][0]["check"] = "private-new"
        self.assertEqual(mission.plan_facts(original), mission.plan_facts(latest))
        with patch.object(plan, "enabled", return_value=True), patch.object(
                plan, "_remote", original), patch.object(plan, "_read",
                return_value=("b"*40, latest)), patch.object(plan, "_request") as post:
            self.send(f"/approve {job['id']} Проверка макета", 4)
            post.assert_not_called()
            self.assertEqual(plan.current(), latest)
            answer = self.bot.send.call_args.args[1]
            self.assertIn("изменился", answer)
            self.assertNotIn("private-", answer + result)
            self.assertEqual(self.conn.request.call_count, 1)

    def test_cached_plan_does_not_start_an_approvable_review(self):
        from skynet_runtime import owner_plan as plan
        self.send("/ai on")
        self.send("Задача: Сверить макет", 2)
        self.send("Срочно", 3)
        cached = plan._Plan(dict(tasks=[], reviews=[], priorities={}), self.store.now(), True)
        with patch.object(plan, "_remote", cached):
            answer = self.agent.run_job(self.store.next_job())
        self.conn.request.assert_not_called()
        self.assertIn("/agenda", answer)
        self.assertNotIn("/approve", answer)

    def test_review_version_rolls_back_with_failed_notification(self):
        import sqlite3
        self.send("/ai on")
        self.send("Задача: Проверить макет", 2)
        self.send("Обычно", 3)
        job = self.store.next_job()
        result = self.agent.run_job(job)
        self.assertIn("/approve", result)
        with patch.object(self.store, "_queue_job_notifications", side_effect=sqlite3.IntegrityError):
            with self.assertRaises(sqlite3.IntegrityError):
                self.store.finish_job(job["id"], result, job["lease_generation"], {42})
        row = self.store.db.execute("SELECT status,payload FROM jobs WHERE id=?", (job["id"],)).fetchone()
        self.assertEqual(row["status"], "running")
        self.assertNotIn("reviewed_plan", json.loads(row["payload"]))
        self.assertFalse(self.store.finish_job(job["id"], result, job["lease_generation"]+1, {42}))
        self.assertTrue(self.store.finish_job(job["id"], result, job["lease_generation"], {42}))
        self.assertEqual(self.conn.request.call_count, 1)

    def test_plain_reply_cannot_supply_approval_version(self):
        from skynet_runtime import owner_plan as plan, mission
        self.send("/ai on")
        data = dict(priorities={}, tasks=[], reviews=[])
        n = self.store.enqueue("deepseek_chat", dict(owner_task="обычно", telegram_user_id=42,
            telegram_chat_id=42, reviewed_plan=mission.plan_version(data).hex()), priority=10)
        job = self.store.next_job()
        reply = f"Разбор поручения #{n} · обычно"
        self.assertTrue(self.store.finish_job(n, reply, job["lease_generation"], {42}))
        with patch.object(plan, "enabled", return_value=True), patch.object(
                plan, "_remote", None), patch.object(plan, "_read",
                return_value=("b"*40, data)), patch.object(plan, "_request") as post:
            self.send(f"/approve {n} Проверка макета", 2)
            post.assert_not_called()
            self.assertIn("неизвестна", self.bot.send.call_args.args[1])
            data["tasks"].append(dict(id=f"tg-{n}", title="Проверка макета", source="telegram",
                                      section="tg", priority="normal", status="done"))
            self.send(f"/approve {n} Проверка макета", 3)
            self.assertIn("уже", self.bot.send.call_args.args[1])
            post.assert_not_called()

    def test_changed_criterion_with_identical_summary_cannot_be_approved(self):
        from skynet_runtime import mission, owner_plan
        self.send("/ai on")
        self.send("Задача: Сверить готовность макета", 2)
        self.send("Срочно", 3)
        job = self.store.next_job()
        task = dict(id="site-1", source="site", status="doing", priority="normal",
                    title="private-title", check="private-first")
        plan = dict(tasks=[task], reviews=[], priorities={})
        response = self.conn.getresponse.return_value
        body = response.read.return_value

        def revise(*args):
            task["check"] = "private-second"
            return body

        response.read.side_effect = revise
        with patch.object(owner_plan, "current", return_value=plan):
            before = mission.current_plan()
            answer = self.agent.run_job(job)
            self.assertEqual(before, mission.current_plan())
        self.assertEqual(self.conn.request.call_count, 1)
        self.assertNotIn("private-", self.conn.request.call_args.args[2].decode())
        self.assertNotIn("private-", answer)
        self.assertTrue(self.store.finish_job(job["id"], answer, job["lease_generation"], {42}))
        with patch.object(owner_plan, "enabled", return_value=True), patch.object(owner_plan, "_publish") as publish:
            self.send(f"/approve {job['id']} Проверка макета", 4)
            publish.assert_not_called()
            self.assertIn("Нужен завершённый разбор", self.bot.send.call_args.args[1])
        self.assertIn("изменился", answer)
        self.assertNotIn("/approve", answer)

    def test_owner_failed_analysis_cannot_be_approved(self):
        from skynet_runtime import owner_plan as plan
        self.enable_audit_feeds()
        self.send("/ai on")
        self.send("Задача: Проверь источники", 2)
        self.send("Позже", 3)
        job = self.store.next_job()
        self.conn.getresponse.return_value.status = 503
        result = self.agent.run_job(job)
        self.assertIn("Пояснение модели недоступно", result)
        self.assertNotIn("/approve", result)
        self.store.finish_job(job["id"], result, job["lease_generation"], {42})
        with patch.object(plan, "enabled", return_value=True), patch.object(plan, "_publish") as publish:
            self.send(f"/approve {job['id']} Проверка поиска", 4)
            self.assertIn("Нужен завершённый разбор", self.bot.send.call_args.args[1])
            publish.assert_not_called()

    def test_audit_native_once_and_fallback(self):
        self.enable_audit_feeds()
        self.send("/ai on")
        self.send("Где потерялись заявки?", 2)
        r = self.conn.getresponse.return_value
        r.read.side_effect = [self.tool_reply(("audit_sources", {}), ("audit_sources", {})), OSError()]
        from skynet_runtime import engineering
        with patch.object(engineering, "probe", wraps=engineering.probe) as probe:
            result = self.agent.run_job(self.store.next_job())
        self.assertEqual(probe.call_count, 15)
        self.assertEqual(result.count("15/15"), 1)
        self.assertIn("Пояснение модели недоступно", result)
        self.assertEqual(self.conn.request.call_count, 2)
        self.assertTrue(self.store.market_state("dev")["blocked"])

    def test_audit_rejects_model_arguments_and_respects_pause(self):
        self.enable_audit_feeds()
        self.send("/ai on")
        self.send("Как идёт поиск?", 2)
        r = self.conn.getresponse.return_value
        r.read.side_effect = [self.tool_reply(("audit_sources", {"url":"https://example.org"})), r.read.return_value]
        with patch("skynet_runtime.source_audit.run") as audit:
            self.assertEqual(self.agent.run_job(self.store.next_job()), "ответ")
            self.send("/audit", 3, user=7)
            self.send("/audit test", 4)
            self.store.set_paused(True)
            self.send("/audit", 5)
            audit.assert_not_called()

    def test_natural_audit_without_dialogue_or_forwarded_execution(self):
        self.enable_audit_feeds()
        self.send("Скайнет, проверь источники заказов")
        self.assertIn("15/15", self.bot.send.call_args.args[1])
        with patch("skynet_runtime.source_audit.run") as audit:
            self.send("Не проверяй источники", 2)
            self.send("Проверь источники", 3, forward_origin={"type":"user"})
            self.send("Проверь источники", 4, user=7)
            audit.assert_not_called()
        self.http.assert_not_called()
        self.assertIsNone(self.store.next_job())

    def test_audit_offline_and_failed_first_request(self):
        self.enable_audit_feeds()
        self.send("/audit")
        self.assertIn("15/15", self.bot.send.call_args.args[1])
        self.http.assert_not_called()
        self.send("/ai on", 2)
        self.send("Проверь ленты заказов", 3)
        self.conn.getresponse.return_value.status = 503
        result = self.agent.run_job(self.store.next_job())
        self.assertIn("15/15", result)
        self.assertIn("недоступно", result)
        self.assertEqual(self.conn.request.call_count, 1)

    def test_gemini_reproduction_and_native_tools(self):
        self.send("/ai on")
        self.send("Объясни, как ты видишь свой код?",2)
        job = self.store.next_job()
        self.assertEqual(job["kind"],"deepseek_chat")
        r = self.conn.getresponse.return_value
        final = json.loads(r.read.return_value)
        final["usage"] = {"prompt_tokens":800,"completion_tokens":100}
        r.read.side_effect = [self.tool_reply(("list_files",{}),("module_outline",{"filename":"agent.py"}),
                                             ("work_status",{})),json.dumps(final).encode()]
        result = self.agent.run_job(job)
        self.assertIn("список модулей",result)
        self.assertTrue(result.startswith("ответ"))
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
        self.bot.send.assert_called_with(42,result,review_job=job["id"])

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

    def test_live_followups_use_server_facts_even_with_chat(self):
        self.send("/ai on")
        with patch.dict(os.environ,{"RAILWAY_GIT_COMMIT_SHA":"a"*40,"SKYNET_GITHUB_TOKEN":""}):
            for n,phrase in enumerate(("А сейчас видишь свой код?",
                "То есть ты и строить на гитхабе не можешь? И строить скайнет не можешь? И развиваться сам не можешь?"),2):
                self.send(phrase,n)
                job = self.store.next_job()
                self.assertEqual(job["kind"],"deepseek_chat")
                result = self.agent.run_job(job)
                self.assertTrue(result.startswith("ответ"))
                body = json.loads(self.conn.request.call_args.args[2])
                facts = body["messages"][0]["content"]
                for required in ("Agent.run_job","a"*12,"Права записи нет","Мастерская выключена"):
                    self.assertIn(required,facts)
                self.store.finish_job(job["id"],result,job["lease_generation"])
        self.assertIsNone(self.store.next_job())
        self.assertEqual(self.conn.request.call_count,2)

    def test_read_range_and_stale_context(self):
        from skynet_runtime.director_core import read_file, installed_modules, module_outline
        point = module_outline(installed_modules()["agent.py"])["Agent.run_job"]
        self.assertIn("def run_job",read_file("agent.py",point,point))
        for args in (("../agent.py",1,1),("agent.py",1,41),("agent.py",True,4),("agent.py",0,1)):
            self.assertIn("до 40",read_file(*args))
        root = Path(self.store.path).parent
        (root/"sample.py").write_text('def call():\\n    answer = """hidden\\nsecret""" # hidden\\n    return answer'.replace("\\n","\n"))
        with patch("skynet_runtime.director_core._PACKAGE",root):
            excerpt = read_file("sample.py",3,4)
            self.assertIn("return answer",excerpt)
            self.assertNotIn("secret",excerpt)
            self.assertNotIn("hidden",excerpt)
        self.send("/ai on")
        self.send("Старый контекст",2)
        job = self.store.next_job()
        self.store.finish_job(job["id"],"OLD_DENIAL",job["lease_generation"])
        self.send("Объясни работу Agent.run_job в agent.py",3)
        r = self.conn.getresponse.return_value
        r.read.side_effect = [self.tool_reply(("read_file",dict(file_path="agent.py",start_line=point,end_line=point+2))),
                              r.read.return_value]
        self.agent.run_job(self.store.next_job())
        body = json.loads(self.conn.request.call_args.args[2])
        self.assertNotIn("OLD_DENIAL",str(body))
        self.assertEqual(body["messages"][-1]["role"],"tool")
        self.assertIn("def run_job",body["messages"][-1]["content"])

    def test_intent_not_a_question_or_negation(self):
        from skynet_runtime import workshop
        for n,q in enumerate(("Строй Скайнет?","Не строй Скайнет","Строй Скайнет и купи сервер","Скажи «строй Скайнет»"),1):
            self.send(q,n)
            self.assertFalse(workshop.state(self.store,42))
        self.send("Скайнет, запусти сборку Linevia, пожалуйста!",7)
        self.assertTrue(workshop.state(self.store,42)["enabled"])
        self.send("Останови мастерскую?",8)
        self.assertTrue(workshop.state(self.store,42)["enabled"])

    def test_backup_check_read_only(self):
        self.send("Проверь резервную копию на Railway")
        self.assertIn("нет доступной",self.bot.send.call_args.args[1])
        target = self.store.create_backup()
        before = target.read_bytes()
        self.send("Проверь бэкап",2)
        self.assertIn("Целостность",self.bot.send.call_args.args[1])
        self.assertEqual(target.read_bytes(),before)
        target.write_bytes(b"not sqlite")
        self.send("Проверь резервную копию",3)
        self.assertIn("Не удалось",self.bot.send.call_args.args[1])
        self.http.assert_not_called()

    def test_owner_snapshot(self):
        from skynet_runtime.workshop import desktop
        with self.assertRaises(PermissionError):
            desktop(self.store,self.s,13)
        with patch("urllib.request.urlopen") as post:
            post.return_value.__enter__.return_value.read.return_value=b'{"ok":true}'
            self.send("Пришли рабочий стол",1,user=7)
            self.send("Пришли рабочий стол",2)
            post.assert_called_once()
            data = post.call_args.args[0].data
            self.assertIn(b'Skynet-Desk.html',data)
            self.assertIn(b'overviewPane',data)
            self.assertNotIn(b'synthetic-key',data)

    def test_release_pinned_to_one_product_and_consumed_once(self):
        from skynet_runtime import release
        self.send("Строй Скайнет",1)
        with patch.dict(os.environ,{"SKYNET_GITHUB_TOKEN":"", "RAILWAY_GIT_BRANCH":release._BRANCH,
                                    "RAILWAY_GIT_COMMIT_SHA":"b"*40}):
            self.send("/release",2)
            self.assertIn("Права записи нет",self.bot.send.call_args.args[1])
            self.http.assert_not_called()
            os.environ["SKYNET_GITHUB_TOKEN"]="test-only"
            self.send("Подготовь коммит Linevia",3)
            prompt = self.bot.send.call_args.args[1]
            command = prompt.split("«Подтверждаю GitHub ")[1].split("»")[0]
            self.send("Подтверждаю GitHub "+command+"?",4)
            self.send("Подтверждаю GitHub "+command,5,user=17)
            self.http.assert_not_called()
            self.conn.getresponse.return_value.read.return_value = json.dumps(
                {"data":{"createCommitOnBranch":{"commit":{"oid":"a"*40}}}}).encode()
            self.send("Подтверждаю GitHub "+command,6)
            self.assertIn("a"*40,self.bot.send.call_args.args[1])
            self.send("Подтверждаю GitHub "+command,7)
            self.conn.request.assert_called_once()
            data = json.loads(self.conn.request.call_args.args[2])["variables"]["input"]
            self.assertEqual(data["expectedHeadOid"],"b"*40)
            self.assertEqual(data["branch"]["branchName"],release._BRANCH)
            self.assertEqual([f["path"] for f in data["fileChanges"]["additions"]],["deliver/Linevia-CRM.html"])

    def test_release_rejects_expired_or_changed_version(self):
        from skynet_runtime import release
        self.send("Строй Скайнет",1)
        with patch.dict(os.environ,{"SKYNET_GITHUB_TOKEN":"fake", "RAILWAY_GIT_BRANCH":release._BRANCH,
                                    "RAILWAY_GIT_COMMIT_SHA":"b"*40}):
            self.send("/release",2)
            confirm = "Подтверждаю GitHub "+self.bot.send.call_args.args[1].split("«Подтверждаю GitHub ")[1].split("»")[0]
            with patch("skynet_runtime.release.time.time",return_value=1e11):
                self.send(confirm,3)
            os.environ["RAILWAY_GIT_COMMIT_SHA"]="c"*40
            self.send(confirm,4)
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
