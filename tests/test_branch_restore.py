"""Plan handover must not dispatch recovery through the development worker."""
import unittest
from unittest.mock import patch
from skynet_runtime import continuation, plan_checks


class BranchRestore(unittest.TestCase):
    task = dict(id="migration-restore", source="chat", priority="direct",
                section="rail", status="planned", operation="restore-check", title="Проверка")

    def test_restore_keeps_current_work_and_is_not_executed_by_planner(self):
        current = dict(id="development", source="chat", priority="direct", status="doing")
        with patch.dict(plan_checks.ACTIONS, {"restore-check": self.fail}):
            before = continuation.next_work(dict(tasks=[current]), [], {"development"})
            after = continuation.next_work(dict(tasks=[current, self.task]), [], {"development"})
        self.assertEqual(after, before)
        self.assertEqual(self.task["status"], "planned")

    def test_unrelated_and_blocked_work_retains_its_handler(self):
        for change in (dict(source="site", priority="normal"), dict(operation="other"), dict(operation=None)):
            item = dict(self.task, **change)
            result = continuation.next_work(dict(tasks=[item]), [], set())
            self.assertEqual((result["action"], result["unsupported"]), ("handler", 1))
        waiting = continuation.next_work(dict(tasks=[dict(self.task, after="missing")]), [], set())
        self.assertEqual((waiting["action"], waiting["waiting"]), ("wait", 1))
        blocked = continuation.next_work(dict(tasks=[self.task]), [dict(code="guard", state="blocked")], set())
        self.assertEqual(blocked["action"], "repair")
