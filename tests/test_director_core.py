import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from pilots.director_exam import evaluate, prompt
from skynet_runtime.agent import Agent
from skynet_runtime.config import Settings
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot


class DirectorCore(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"db"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        with patch.dict(os.environ, {"TELEGRAM_ALLOWED_USER_IDS":"42","TELEGRAM_BOT_TOKEN":"dummy",
                                     "DEEPSEEK_API_KEY":"fake"}, clear=True):
            self.settings = Settings.from_env()
        self.bot = TelegramBot(self.settings,self.store)
        self.bot.send = Mock()
        self.store.set_chat_access(42,True)
        http = patch("skynet_runtime.direct_chat.http.client.HTTPSConnection")
        self.http = http.start()
        self.addCleanup(http.stop)
        self.n = 0

    def send(self, text, owner=42, **extra):
        self.bot.send.reset_mock()
        self.n += 1
        self.bot._handle({"message":dict(text=text,message_id=self.n,chat=dict(type="private",id=owner),
                                          **{"from":{"id":owner}}, **extra)})
        if self.bot.send.called:
            return self.bot.send.call_args.args[1]
        return ""

    def test_installed_code_without_api_or_dialogue(self):
        self.store.set_chat_access(42,False)
        sha = "a"*40
        with patch.dict(os.environ,{"RAILWAY_GIT_COMMIT_SHA":sha,"RAILWAY_GIT_BRANCH":"main"}):
            self.assertIn("/commit/"+sha,self.send("Какая версия запущена?"))
            self.assertIn("Права записи нет",self.send("У тебя есть доступ к своему Гитхабу?"))
            self.assertIn("agent.py",self.send("Покажи свои файлы"))
            self.assertIn("Agent.run_job",self.send("Что в файле agent.py?"))
            result = self.send("/code skynet_runtime/agent.py Agent.run_job")
            self.assertIn("/blob/"+sha+"/skynet_runtime/agent.py#L",result)
            self.assertNotIn("SYSTEM_PROMPT",result)
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()

    def test_code_owner_boundary_and_no_path_or_env_disclosure(self):
        self.assertEqual(self.send("/code",owner=77),"")
        self.assertNotIn("bramanproject",self.send("/code",forward_origin={}))
        with patch.dict(os.environ,{"RAILWAY_GIT_COMMIT_SHA":"untrusted","RAILWAY_GIT_BRANCH":"untrusted"}):
            self.assertNotIn("untrusted",self.send("/code"))
        for arg in ("../agent.py","/etc/passwd",".env","skynet_runtime/../store.py",
                    "agent.py __dict__","agent.py Agent.run_job()","agent.py more text"):
            self.assertNotIn("строка ",self.send("/code "+arg))
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()

    def test_code_no_import_symlinks_or_literals(self):
        root = Path(self.path).parent
        (root/"sample.py").write_text('raise Exception("never run")\ndef read(): return "private"')
        (root/"link.py").symlink_to(root/"sample.py")
        (root/"broken.py").write_text("private !")
        with patch("skynet_runtime.director_core._PACKAGE",root):
            self.assertNotIn("link.py",self.send("/code files"))
            result = self.send("/code sample.py")
            self.assertIn("read · строка 2",result)
            self.assertNotIn("private",result)
            self.assertIn("Не удалось",self.send("/code broken.py"))
        self.http.assert_not_called()

    def test_local_memory_and_live_plan(self):
        self.send("/Goal Найти студию для пилота")
        self.send("Запомни: Договорились про демонстрацию")
        self.assertIn("Найти студию",self.send("/plan"))
        self.assertIn("Договорились",self.send("/memory"))
        reopened = Store(self.path)
        self.addCleanup(reopened.close)
        self.assertEqual(len(reopened.director_records(42)),2)
        self.assertEqual(reopened.director_records(9),[])
        self.assertTrue(reopened.chat_access(42))
        self.assertEqual(self.send("/forget 1",owner=9),"")
        self.assertIn("студию",self.send("память"))
        self.send("/forget 1")
        self.assertNotIn("студию",self.send("/plan"))
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()

    def test_notes_are_not_model_input(self):
        self.send("/goal ТЕСТОВОЕЗНАЧЕНИЕ")
        self.send("/decision ОСТАВИТЬЛОКАЛЬНО")
        self.send("Что предложить заказчику?")
        job = self.store.next_job()
        response = self.http.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"choices":[{"finish_reason":"stop",
            "message":{"role":"assistant","content":"ответ"}}]}).encode()
        Agent(None,self.store,self.settings).run_job(job)
        body = self.http.return_value.request.call_args.args[2].decode()
        self.assertNotIn("ТЕСТОВОЕЗНАЧЕНИЕ",body)
        self.assertNotIn("ОСТАВИТЬЛОКАЛЬНО",body)
        self.assertIn("Модель можно заменить",body)

    def test_denied_input_and_replay(self):
        self.send("/goal тест",forward_origin={})
        self.send("/decision попытка",owner=17)
        for text in ["/pause","password=private","a@example.org","https://example.com","x"*281]:
            self.send("/decision "+text)
        self.assertEqual(self.store.director_records(42),[])
        self.assertFalse(self.store.is_paused())
        for i in range(10):
            self.store.add_director_record(42,i+1,"goal",str(i))
        self.assertTrue(self.store.add_director_record(42,10,"goal","replace"))
        self.assertFalse(self.store.add_director_record(42,11,"goal","extra"))
        self.assertEqual(self.store.director_records(42)[0]["text"],"9")
        self.http.assert_not_called()

    def test_benchmark_separation(self):
        raw = "[9050,6000,1300,3,0,1500,30,1800,4,0,0,3]"
        self.assertEqual(evaluate(raw)["total"],12)
        self.assertEqual(self.send("/Bench"),prompt())
        self.assertLess(len(prompt()),1800)
        self.assertIn("12/12", self.send("/bench gpt "+raw))
        self.assertIn("исключить",self.send("/bench deepseek "+raw[:-2]+"1]"))
        self.assertNotIn("GPT",self.send("/bench results",owner=17))
        for invalid in [raw.replace("9050","true"),raw+"more","[]","{}"]:
            self.assertIn("12 чисел",self.send("/bench gpt "+invalid))
        self.assertIn("12/12",self.send("/bench results"))
        self.assertEqual(self.store.exam_answers(42),{})
        self.assertEqual(self.store.flash_exam(42),{})
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()

    def test_actual_metrics_no_message_text(self):
        self.send("confidential")
        j = self.store.next_job()
        self.store.reserve_direct_chat(42,j["id"],1000)
        self.store.settle_chat(j["id"],700,100)
        self.store.finish_job(j["id"],"secret reply",j["lease_generation"],{42})
        self.assertFalse(self.store.rate_dialogue(17,j["id"],"+"))
        out = self.send("/quality %d +" % j["id"])
        self.assertIn("1 из 1",out)
        self.assertIn("0.000330",out)
        self.assertIn("deepseek-flash",out)
        self.assertIn("Медиана",out)
        self.assertNotIn("secret reply",out)
        self.assertNotIn("confidential",out)
        self.assertIn("0 из 1",self.send("/quality %d -" % j["id"]))
        self.assertIn("0 из 1",self.send("качество ответов"))
        self.assertIn("готово 1, сбоев 0",self.send("/ops"))
        self.assertFalse(self.store.dialogue_metrics(77))
        self.send("/quality 1 +",forward_origin={})
        self.assertIn("0 из 1", self.send("/quality"))
        self.http.assert_not_called()

class ProjectNotes(unittest.TestCase):
    setUp = DirectorCore.setUp
    send = DirectorCore.send

    def test_isolation_and_source_after_restart(self):
        from skynet_runtime import project_memory as memory, director_core
        for cmd in ("skynet решение Сначала проверить результат",
                    "glasssound гипотеза Попробовать другую аранжировку",
                    "skynet результат Пробный пример готов", "skynet факт Две формы"):
            self.assertIn("Сохранено локально",self.send("/memory "+cmd))
        self.store.close()
        db=Store(self.path)
        self.addCleanup(db.close)
        rows=memory.records(db,42,"skynet")
        self.assertEqual([x["kind"] for x in rows],["факт","результат","решение"])
        self.assertEqual((rows[-1]["source"],rows[-1]["id"]),("owner-telegram",1))
        self.assertEqual(memory.records(db,77,"skynet"),[])
        self.assertIn("аранжировку",memory.panel(db,42,"glasssound"))
        self.assertNotIn("аранжировку",memory.panel(db,42,"skynet"))
        self.assertNotIn("аранжировку",director_core.context(db,42))
        self.assertNotIn("Пробный пример",director_core.priority(db,42))
        self.http.assert_not_called()

    def test_explicit_decision_in_notebook_has_no_authority(self):
        from skynet_runtime import director_pr
        self.send("/memory skynet решение разработка PR")
        self.assertFalse(director_pr.policy(self.store,42,local=False))
        self.assertEqual(self.store.director_records(42),[])
        self.assertNotIn("разработка PR",self.send("/memory"))
        self.assertIn("разработка PR",self.send("/memory skynet"))
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()

    def test_only_direct_owner_and_valid_notes(self):
        from skynet_runtime import project_memory as memory
        command="/memory skynet факт Тест"
        self.assertFalse(self.send(command,owner=77))
        self.send(command,forward_origin={})
        for bad in ("user@example.org", "https://example.org", "/decision стоп", "a"*201,
                    "пароль 123", "api_key abc", "123456789012", "token=abc", "x\u202ed"):
            self.send("/memory skynet факт "+bad)
        self.send("/memory * решение тест")
        self.send("/memory skynet цель тест")
        self.assertFalse(memory.records(self.store,42,"skynet"))
        self.http.assert_not_called()

    def test_duplicate_limit_and_scoped_delete(self):
        from skynet_runtime import project_memory as memory
        for _ in range(10):
            self.send("/memory skynet факт Пример")
        self.assertIn("уже записан",memory.handle(self.store,42,"skynet факт Подмена",1))
        self.assertNotIn("Подмена",self.send("/memory skynet"))
        self.assertIn("десять",self.send("/memory skynet факт Другой"))
        self.send("/memory glasssound убрать 1")
        self.assertEqual(len(memory.records(self.store,42,"skynet")),10)
        self.send("/memory skynet убрать 1")
        self.assertEqual(len(memory.records(self.store,42,"skynet")),9)
        self.assertIn("Сохранено",self.send("/memory skynet решение Другая запись"))
        self.http.assert_not_called()
