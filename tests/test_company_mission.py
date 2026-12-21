import json
import tempfile
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace
import time
from uuid import uuid4

from skynet_runtime import mission, agent, web_dialogue, direct_chat, owner_plan, media_sync, finance_snapshot
from skynet_runtime.store import Store


class CompanyMission(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(temp.name + "/db")
        self.addCleanup(self.store.close)
        self.store.set_chat_access(42,True)
        self.s = SimpleNamespace(telegram_allowed_user_ids={42},deepseek_key="fake",funded_model_ready=False)
        self.obj = dict(kind="ask",id=str(uuid4()),at=int(time.time()),message="Кто ты?")
        self.job = dict(id=9,owner_telegram_user_id=42,
                        payload=dict(text="Кто ты?",telegram_user_id=42,telegram_chat_id=42))

    def test_both_channels_use_one_local_answer_without_charge(self):
        with patch.object(direct_chat,"_request") as remote:
            response=web_dialogue.respond(self.store,self.s,self.obj)
            self.assertEqual(response["source"],"mission")
            self.assertEqual(response["answer"],direct_chat.ask(self.store,self.s,self.job))
            for word in ("вся виртуальная компания","личный ИИ-помощник","чистый доход","учиться","липсинк"):
                self.assertIn(word,response["answer"])
            self.store.set_chat_access(42,False)
            self.assertEqual(web_dialogue.respond(self.store,self.s,self.obj),{"error":"disabled"})
            remote.assert_not_called()

    def test_real_request_assembly_omits_private_data_and_obsolete_history(self):
        old="Я помощник владельца по продажам"
        plan = dict(priorities={"media":"system","PRIVATE":"later"},reviews=["PRIVATE"],
                    tasks=[dict(id="routes-20261221",source="chat",title="PRIVATE",priority="direct",status="doing"),
                           dict(id="PRIVATE",source="site",title="PRIVATE",priority="urgent",status="blocked")])
        self.obj.update(message="Куда движется компания?", turns=[["Привет",old]])
        self.job["payload"]["text"]=self.obj["message"]
        with patch.object(owner_plan,"current",return_value=plan), patch.object(
                self.store,"recent_owner_dialogue",return_value=[dict(user="Привет",assistant=old)]), patch.object(
                direct_chat,"_dialogue",return_value=old) as talk:
            self.assertIn(mission.MISSION,web_dialogue.respond(self.store,self.s,self.obj)["answer"])
            self.assertIn(mission.MISSION,direct_chat.ask(self.store,self.s,self.job))
            self.assertEqual(talk.call_count,2)
            for call in talk.call_args_list:
                messages=call.args[4]
                self.assertEqual(len(messages),2)
                prompt=messages[0]["content"]
                self.assertIn(mission.current_plan(),prompt)
                self.assertIn("Медиастудия",prompt)
                self.assertIn("нужно решение",prompt)
                self.assertIn("в работе",prompt)
                self.assertIn(mission.MISSION,prompt)
                self.assertNotIn("PRIVATE",prompt)
                self.assertNotIn("помощник владельца по продажам",prompt)
            self.assertIn(mission.MISSION,agent.SYSTEM_PROMPT)

    def test_no_stale_approval(self):
        self.job["payload"].update(text="Проверить задачу",owner_task="срочно")
        plan = dict(tasks=[], reviews=[], priorities={})

        def change_priority(*args):
            plan["priorities"]["media"] = "system"
            return "analysis"

        with patch.object(owner_plan, "current", return_value=plan), patch.object(
                direct_chat, "_dialogue", side_effect=change_priority):
            answer = direct_chat.ask(self.store, self.s, self.job)
            self.assertNotIn("/approve", answer)
            self.assertIn("изменился", answer)
            self.assertIn("Медиастудия", answer)

    def test_private_review_change_cancels_question_in_both_channels(self):
        self.job["payload"].update(text="Сверить макет", owner_task="обычно")
        self.obj.update(message="С чего начать?")
        review = dict(id="example", answer="private-old", blocked=True)
        plan = dict(tasks=[], reviews=[review], priorities={})

        def revise(*args):
            review["answer"] = "private-new"
            return "[OWNER_DECISION] Уточнить прежнее условие?"

        with patch.object(owner_plan, "current", return_value=plan), patch.object(
                direct_chat, "_dialogue", side_effect=revise) as model, patch(
                "skynet_runtime.owner_cycle.put") as deliver:
            self.assertEqual(web_dialogue.respond(self.store, self.s, self.obj), {"error":"unverified"})
            review["answer"] = "private-old"
            answer = direct_chat.ask(self.store, self.s, self.job)
            deliver.assert_not_called()
            self.assertIn("изменился", answer)
            self.assertNotIn("private-", answer)
            self.assertEqual(model.call_count, 2)
            for call in model.call_args_list:
                self.assertNotIn("private-", str(call.args[4]))

    def test_reordered_keys_do_not_cancel_current_analysis(self):
        self.job["payload"].update(text="Сверить макет", owner_task="обычно")
        plan = dict(priorities={}, reviews=[], tasks=[])

        def refresh(*args):
            plan["priorities"] = plan.pop("priorities")
            return "Разбор готов"

        with patch.object(owner_plan, "current", return_value=plan), patch.object(
                direct_chat, "_dialogue", side_effect=refresh) as talk:
            answer = direct_chat.ask(self.store, self.s, self.job)
            talk.assert_called_once()
            self.assertIn("/approve 9", answer)
            self.assertIn("Разбор готов", answer)

    def test_usage_mirror_retries_same_snapshot_and_separates_reservation(self):
        deliver=Mock(side_effect=TimeoutError)
        self.assertTrue(self.store.reserve_direct_chat(42,"fake",4000))
        with self.assertRaises(TimeoutError):
            finance_snapshot.sync_usage(self.store, deliver)
        first=deliver.call_args.args[0]
        self.assertEqual(first["value"]["reserved"],1)
        self.assertEqual(first["value"]["spent"],0)
        deliver.side_effect=lambda data: {"id":data["id"]}
        finance_snapshot.sync_usage(self.store,deliver)
        self.assertEqual(first,deliver.call_args.args[0])
        finance_snapshot.sync_usage(self.store,deliver)
        self.assertEqual(deliver.call_count,2)
        self.store.settle_chat("fake",120,5)
        self.store.set_paused(True)
        finance_snapshot.sync_usage(self.store,deliver)
        self.assertEqual(deliver.call_count,2)
        self.store.set_paused(False)
        finance_snapshot.sync_usage(self.store,deliver)
        latest=deliver.call_args.args[0]["value"]
        self.assertEqual((latest["inTokens"],latest["outTokens"],latest["reserved"]),(120,5,0))
        self.assertNotIn("fake",json.dumps(latest))

    def test_sync(self):
        self.assertTrue(media_sync.self_check())
        mixed=media_sync.measure([0,40,120,160,200],[120,180],[80,140],30)
        self.assertEqual(mixed,dict(shifted=True,offset_ms=-40,gaps=[2],wrong_rate=True))
        with self.assertRaises(ValueError):
            media_sync.measure([0,40,40,80],[20],[20],25)
