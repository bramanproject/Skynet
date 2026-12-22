"""Audit 15. Only fixed phrases and synthetic source references."""
import unittest
from copy import deepcopy

from skynet_runtime.decision_lookup import warnings


def pair(first, second):
    return [dict(kind="решение", text=text, id=i, source="owner-telegram",
                 created="2026-12-22T09:00:00+00:00")
            for i, text in enumerate((first, second), 1)]


class RephrasedWarnings(unittest.TestCase):
    def test_backup_alias_preserves_scope_and_only_reports_references(self):
        for alias in ("бэкап", "бекап", "резервную копию"):
            rows = pair("Проверять резервную копию макета 07",
                        f"Не проверять {alias} макета 07.")
            before = deepcopy(rows)
            alerts = warnings(rows, "2026-12-22", only=2)
            self.assertEqual(len(alerts), 1)
            self.assertIn("Противоречие", alerts[0])
            self.assertIn("№1, №2", alerts[0])
            self.assertNotIn("макета", alerts[0])
            self.assertEqual(warnings(rows, "2026-12-22", only=3), [])
            self.assertEqual(rows, before)

    def test_explicit_negative_switch(self):
        rows = pair("Включить сводку", "Не включать сводку до 2026-12-22")
        current = warnings(rows, "2026-12-22")
        self.assertEqual(len(current), 1)
        self.assertIn("Противоречие", current[0])
        later = warnings(rows, "2026-12-23")
        self.assertEqual(len(later), 1)
        self.assertIn("Истёк срок", later[0])
        self.assertNotIn("Противоречие", later[0])

    def test_different_qualifiers_and_similar_prefixes_remain_distinct(self):
        for subject in ("бэкап макета 7", "бэкап макета 07 после сверки",
                        "бэкап макета 07а", "бэкап 07 макета", "бэкапы макета 07"):
            self.assertFalse(warnings(pair("Проверять резервную копию макета 07",
                                           "Не проверять " + subject), "2026-12-22"))
        self.assertFalse(warnings(pair("Проверять бэкап", "Не проверять резервную копию2"),
                                  "2026-12-22"))
        self.assertFalse(warnings(pair("Не включать сводку", "Отключить сводку"),
                                  "2026-12-22"))
