import json
import os
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from skynet_runtime import director_pr as pr, direct_chat, senior, owner_cycle, web_dialogue
from skynet_runtime.store import Store


class Pipeline(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db=Store(folder.name+"/test.db")
        self.addCleanup(self.db.close)
        self.db.set_chat_access(42,True)
        self.settings=SimpleNamespace(telegram_allowed_user_ids={42},deepseek_key="dummy",funded_model_ready=False)
        env=patch.dict(os.environ,SKYNET_MAP_TOKEN="x"*45,SKYNET_BRIDGE="y"*45,SKYNET_GITHUB_TOKEN="test",
                       RAILWAY_GIT_BRANCH=pr._BRANCH,RAILWAY_GIT_COMMIT_SHA="a"*40,SKYNET_AUDIT_KEY="")
        env.start()
        self.addCleanup(env.stop)
        self.msg=dict(kind="ask",id=str(uuid4()),at=int(time.time()),message="Краткий план")
        self.plan=dict(tasks=[dict(id=pr.TASK,source="chat",status="doing",priority="direct",pilot="cadence-v1")])

    def ask(self):
        return web_dialogue.respond(self.db,self.settings,self.msg)

    def test_truncated_text_once_no_protocol(self):
        with patch.object(direct_chat,"_request") as request:
            request.return_value={"message":{"content":"Начало ответа"},"finish_reason":"length"}
            response=self.ask()
            self.assertTrue(response["partial"])
            self.assertIn("Начало ответа",response["answer"])
            request.assert_called_once()
            request.return_value["message"]["content"]="<|DSML|invoke>"
            self.assertEqual(self.ask()["error"],"unverified")
            request.return_value["message"]["content"]="password=abc"
            self.assertNotIn("answer",self.ask())
            request.side_effect=RuntimeError("DeepSeek timeout")
            self.assertEqual(self.ask()["error"],"timeout")

    def test_instruction_and_explicit_intake(self):
        self.msg.update(message="Напиши полную инструкцию для чата гпт",turns=[["Как автономно работать?","План"]])
        with patch.object(direct_chat,"_request") as remote:
            self.assertIn("Готовая инструкция",self.ask()["answer"])
            self.msg.update(message="Разработка: измерить накопление погрешности")
            self.assertIn("dev-",self.ask()["answer"])
            self.ask()
            owner_cycle.telegram(self.db,self.settings,"/dev Улучшить синхронизацию",5)
            owner_cycle.telegram(self.db,self.settings,"/dev password=abc",6)
            remote.assert_not_called()
        with patch.object(owner_cycle,"api") as deliver:
            owner_cycle.flush(self.db)
            self.assertEqual(deliver.call_count,2)
            for call in deliver.call_args_list:
                self.assertEqual(call.args[0]["type"],"request")
                self.assertTrue(call.args[0]["id"].startswith("dev-"))

    def test_fixed_branch_and_pr_no_duplicates(self):
        self.db.add_director_record(42,1,"decision","Разработка PR")
        with patch.object(pr.owner_plan,"current",return_value=self.plan), \
             patch.object(pr.owner_plan,"_read",return_value=("a"*40,self.plan)), \
             patch.object(pr,"github",side_effect=[
                {"ref":"refs/heads/"+pr.BRANCH,"object":{"sha":"a"*40}},
                {"data":{"createCommitOnBranch":{"commit":{"oid":"b"*40}}}},
                {"number":2,"head":{"sha":"b"*40,"ref":pr.BRANCH},"base":{"sha":"a"*40,"ref":pr._BRANCH}}
             ]) as call:
            pr.pilot(self.db,42)
            pr.pilot(self.db,42)
            self.assertEqual(call.call_count,3)
            data=call.call_args_list[1].args[2]["variables"]["input"]
            self.assertEqual(data["expectedHeadOid"],"a"*40)
            self.assertEqual([f["path"] for f in data["fileChanges"]["additions"]],[pr.PATH])
            self.assertTrue(call.call_args.args[2]["draft"])
            self.assertEqual(pr.load(self.db)["stage"],"opened")

    def test_pause_and_stale_base_fail_closed(self):
        self.db.add_director_record(42,1,"decision","Разработка PR")
        with patch.object(pr.owner_plan,"current",return_value=self.plan), \
             patch.object(pr.owner_plan,"_read",return_value=("b"*40,self.plan)),patch.object(pr,"github") as call:
            pr.pilot(self.db,42)
            self.db.add_director_record(42,7,"decision","Разработка стоп")
            self.assertFalse(pr.policy(self.db,42))
            with self.assertRaises(PermissionError):
                pr.pilot(self.db,42)
            call.assert_not_called()

    def test_audit_dedup_limits_and_loop(self):
        with patch.object(senior.http.client,"HTTPSConnection") as conn:
            ask=lambda: senior.decision(self.db,"queue","hypothesis",{},lambda:True)[0]
            self.assertEqual(ask(),"off")
            conn.assert_not_called()
            with patch.dict(os.environ,SKYNET_AUDIT_KEY="test",SKYNET_AUDIT_MODEL=senior.MODEL,DEEPSEEK_API_KEY="local",
                            SKYNET_AUDIT_DAILY_USD="0.10",SKYNET_AUDIT_MONTHLY_USD="0.20"):
                response=conn.return_value.getresponse.return_value
                response.status=200
                note=dict(method="critical",risk="tie",note="Гипотеза",next="Контроль")
                response.read.return_value=json.dumps({"choices":[{"finish_reason":"stop",
                    "message":{"role":"assistant","content":json.dumps(note)}}]}).encode()
                for _ in range(2):
                    self.assertEqual(ask(),"done")
                self.assertEqual(conn.call_count,1)
                self.assertEqual(senior.decision(self.db,"queue","resolve",{"coverage":1},lambda:True)[0],"skipped")
                with patch.dict(os.environ,SKYNET_AUDIT_DAILY_USD="0.00001"):
                    self.assertEqual(senior.decision(self.db,"queue","challenge",{},lambda:True)[0],"budget")
                self.assertEqual(conn.call_count,1)

    def test_pause_or_revocation_during_approval_read(self):
        from skynet_runtime.mission import plan_version
        plan=dict(tasks=[],reviews=[],priorities={})
        payload=json.dumps(dict(owner_task="обычно",reviewed_plan=plan_version(plan).hex()))
        with self.db.db:
            self.db.db.execute("INSERT INTO jobs(kind,payload,status,created_at,priority,owner_telegram_user_id,result) VALUES('deepseek_chat',?,'done',?,10,42,'Разбор поручения #1 · пример')",(payload,self.db.now()))
        for action in (lambda:self.db.set_paused(True),lambda:self.db.set_chat_access(42,False)):
            self.db.set_paused(False)
            def read():
                action()
                return "a"*40,dict(plan,tasks=[])
            with patch.object(pr.owner_plan,"_read",side_effect=read),patch.object(pr.owner_plan,"_request") as send:
                reply=pr.owner_plan.handle(self.db,self.settings,42,"/approve 1 Проверить синхронизацию")
                self.assertIn("Запись не запрошена",reply)
                send.assert_not_called()
