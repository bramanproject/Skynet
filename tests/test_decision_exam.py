import unittest
from unittest.mock import patch

from pilots.decision_exam import cautious_reference, compare


def note(i, text):
    return dict(id=i, kind="решение", text=text, source="owner-telegram",
                created="2026-12-22T09:00:00+00:00")


class DecisionExam(unittest.TestCase):
    def setUp(self):
        self.rows = [note(4, "Не проверять бэкап макета.")]
        self.data = {"project-memory:v1:42:demo": self.rows}

    def find(self, query):
        return cautious_reference(self.data, 42, "demo", query)

    def test_false_match_and_scope_shift(self):
        self.assertIsNone(self.find("проверять бэкап макета"))
        self.assertIsNone(self.find("проверять не бэкап макета"))
        self.assertIsNone(self.find("не проверять бэкап"))
        self.assertEqual(self.find("  НЕ проверять  бэкап макета?"),
                         dict(id=4, source="owner-telegram", created="2026-12-22T09:00:00+00:00"))

    def test_never_select_a_winner_or_broaden_scope(self):
        self.rows.append(note(5, "Проверять бэкап макета"))
        self.assertIsNone(self.find("проверять бэкап макета"))
        self.rows.clear()
        self.data["project-memory:v1:42:other"] = [note(5, "Проверять бэкап макета")]
        self.data["project-memory:v1:43:demo"] = self.data["project-memory:v1:42:other"]
        self.assertIsNone(self.find("проверять бэкап макета"))
        self.assertIsNone(cautious_reference(None, 42, "demo", "проверять бэкап макета"))

    def test_ordinary_synonyms_survive_and_limits_are_exposed(self):
        self.rows[:] = [note(2, "Повторы email при импорте")]
        self.assertEqual(self.find("дубли почты")["id"], 2)
        self.rows[:] = [note(3, "Импорт таблицы только после сверки")]
        self.assertIsNone(self.find("импорт таблицы"))
        self.rows[:] = [note(1, "Не проверять бэкап")]
        self.assertEqual(self.find("не проверять резервную копию")["id"], 1)
        self.assertIsNone(self.find("проверять резервную копию"))
        self.rows[:] = [note(3, "Не проверять резервную копию 07")]
        self.assertEqual(self.find("не проверять бэкап 07")["id"], 3)
        self.assertIsNone(self.find("не проверять бэкап"))

    def test_direction_is_not_a_bag_of_words(self):
        for item in ("макет", "таблицу", "отчёт"):
            request = f"Перенести {item} из папки 07 в папку 12"
            self.rows[:] = [note(4, f"Перенести {item} из папки 12 в папку 07")]
            self.assertIsNone(self.find(request))
            self.rows[:] = [note(4, request + ".")]
            self.assertEqual(self.find(request)["id"], 4)
            self.assertIsNone(self.find(f"Перенести {item} в папку 12"))

    def test_score_wrong_references_separately_from_abstentions(self):
        result = compare()
        self.assertEqual(result["cautious"], dict(total=10, wrong=[], missed=[]))
        with patch("pilots.decision_exam.cautious_reference", return_value=None):
            self.assertEqual(compare()["cautious"]["missed"], [5, 6, 7, 9])
        with patch("pilots.decision_exam.cautious_reference", return_value={"id": 99}):
            self.assertEqual(compare()["cautious"]["wrong"], list(range(1, 11)))
