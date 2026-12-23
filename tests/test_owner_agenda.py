import unittest
from unittest.mock import Mock, patch
from skynet_runtime import agenda, learning


class OwnerAgenda(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.state = dict(checks={"order-margin": False, "crm-csv": False}, actions={},
                          versions={k: v[1] for k,v in learning.SKILLS.items()},
                          day="2026-12-20", history=[])
        self.db.learning_snapshot.return_value = self.state

    def test_prioritize_active_failures_only(self):
        with patch.object(agenda, "preferences", return_value={"sales":"system","desk":"long"}):
            self.assertIn(learning.SKILLS["order-margin"][0], learning.priority(self.db))
            self.state["actions"]["repair-order-margin"] = "decided"
            self.assertIn(learning.SKILLS["crm-csv"][0], learning.priority(self.db))
            self.state["lab"] = {"passed": False}
            self.assertIn("/lab", learning.priority(self.db))

    def test_archived_advice_is_separate_after_recovery(self):
        saved = dict(day=self.state["day"], report=learning.priority(self.db))
        before = dict(saved)
        self.state["checks"] = dict.fromkeys(self.state["checks"], True)
        text = agenda.saved_with_current(self.db, saved)
        self.assertIn("пройдены", text.split("История")[0])
        self.assertNotIn("сбой", text.split("История")[0])
        self.assertIn(saved["report"], text)
        self.assertEqual(saved, before)
        self.db.save_review.assert_not_called()

    def test_postpone_one_group_then_change_back(self):
        with patch.object(agenda, "FILE") as file:
            file.read_text.return_value = '{"priorities":{}}'
            baseline = learning.priority(self.db)
            self.assertIn(learning.SKILLS["crm-csv"][0], baseline)
            file.read_text.return_value = '{"priorities":{"desk":"plan"}}'
            self.assertIn(learning.SKILLS["order-margin"][0], learning.priority(self.db))
            file.read_text.return_value = '{"priorities":{"desk":"system"}}'
            self.assertEqual(baseline, learning.priority(self.db))
            old = dict(day="2026-12-18", report=baseline)
            text = agenda.saved_with_current(self.db, old)
            self.assertIn("Мастерская — сейчас", text.split("История")[0])
            self.assertEqual(old["report"], baseline)

    def test_unrelated_changes_leave_checks_untouched(self):
        with patch.object(agenda, "preferences", return_value={"mentor":"goal"}):
            self.assertIn(learning.SKILLS["crm-csv"][0], learning.priority(self.db))
            self.assertIn("Старший брат", agenda.heading())
        self.assertEqual(set(agenda.GROUPS), set(learning.SKILLS))

    def test_closed_list_of_values(self):
        with patch.object(agenda, "FILE") as file:
            file.read_text.return_value = '{"priorities":{"core":"system","desk":"run","x":"long"}}'
            self.assertEqual(agenda.preferences(), {"core":"system"})
            file.read_text.return_value = "bad file"
            self.assertEqual(agenda.preferences(), {})
