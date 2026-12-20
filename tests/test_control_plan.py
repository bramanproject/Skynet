import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from skynet_runtime import owner_plan as plan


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
