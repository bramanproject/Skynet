from copy import deepcopy
import unittest
from unittest.mock import patch

from pilots.development_goals import goals
from skynet_runtime import audit, audit_resume, owner_plan


class DevelopmentGoals(unittest.TestCase):
    def setUp(self):
        self.state, self.tracks, _ = audit_resume.read(audit.PLAN)
        self.changed = []
        self.read = patch.object(audit_resume, "read",
                                 return_value=(self.state, self.tracks, self.changed))
        self.read.start()
        self.addCleanup(self.read.stop)

    def keys(self):
        return {item["step"]: item["key"] for item in goals()}

    def test_bounded_data_only_priority_and_repeat(self):
        self.state[48]["state"] = "partial"
        first = goals()
        self.assertEqual(first, goals())
        self.assertEqual(first[0]["step"], 48)
        self.assertLessEqual(len(first), 12)
        self.assertEqual(len(set(row["key"] for row in first)), len(first))
        for row in first:
            self.assertEqual(set(row), {"key", "step", "goal", "check"})
            self.assertRegex(row["key"], r"^[a-f0-9]{64}$")
            self.assertLessEqual(len(row["goal"]), 200)
            self.assertLessEqual(len(row["check"]), 480)
            self.assertIn(audit.stage_checks()[row["step"]], row["check"])
        self.assertNotIn(49, self.keys())
        self.assertNotIn(50, self.keys())

    def test_consistency_and_dependency_order(self):
        self.state[48].update(state="bench", scope="verified narrow result")
        self.state[49]["next"] = "Проверить отмену для пакета зависимых правил."
        self.state[50]["state"] = "partial"
        self.assertEqual(list(self.keys())[:2], [49, 50])
        self.assertNotIn(48, self.keys())
        self.state[46]["state"] = "partial"
        self.assertTrue({47, 48, 49, 50}.isdisjoint(self.keys()))
        self.assertTrue(self.keys())

    def test_invalid_graph_and_stale_evidence_fail_closed(self):
        for parents in [(48,), (999,), (False,)]:
            with patch.dict(audit.NEEDS, {47: parents}):
                with self.assertRaises(ValueError):
                    goals()
        self.changed.append("some.py")
        with self.assertRaises(ValueError):
            goals()

    def test_retire_completed_or_superseded_follow_up(self):
        self.state[47]["next"] = "На новой задаче измерить пропуски и ложные предложения."
        self.state[52] = {"state": "open"}
        self.assertTrue({47, 52} <= self.keys().keys())
        self.state[47]["next"] = "Новый критерий требует отдельной проверки."
        self.state[52] = {"state": "bench", "scope": "complete"}
        self.assertTrue({47, 52}.isdisjoint(self.keys()))

    def test_identity_tracks_criteria_not_unrelated_evidence_or_private_text(self):
        self.state[48]["state"] = "partial"
        initial = self.keys()
        self.state[48]["scope"] = "new observation"
        self.assertEqual(initial, self.keys())
        self.state[48]["next"] = "untrusted checkpoint data"
        updated = self.keys()
        self.assertNotIn("untrusted checkpoint data", str(goals()))
        self.assertNotEqual(initial[48], updated[48])
        checks = deepcopy(audit.stage_checks())
        checks[48] += " Новое условие."
        with patch.object(audit, "stage_checks", return_value=checks):
            self.assertNotEqual(updated[48], self.keys()[48])

    def test_no_active_owner_audit_no_objective(self):
        with patch.object(owner_plan, "checked", return_value={"tasks": []}):
            self.assertEqual(goals(), [])

    def test_stale_record_quarantines_affected_scope_only(self):
        # Keep one unrelated item open even after the real checkpoint advances.
        self.state[52] = {"state": "open"}
        self.changed.append(self.state[47]["files"][0])
        self.state[47]["state"] = "stale"
        keys = self.keys()
        self.assertFalse({47,48,49,50}.intersection(keys))
        self.assertIn(52, keys)

    def test_document_evidence_controls_lesson_and_follow_up(self):
        self.state[54] = {"state":"open"}
        self.state[53].update(state="bench",scope="verified",
                              next="Автоматизировать извлечение фактов из второго источника.")
        self.assertTrue({53,54} <= self.keys().keys())
        self.state[53]["state"]="stale"
        self.assertTrue({53,54}.isdisjoint(self.keys()))
