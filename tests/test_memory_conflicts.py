from contextlib import closing
from unittest import TestCase
from unittest.mock import patch
import test_director_core
from skynet_runtime import project_memory as memory
from skynet_runtime.store import Store


class Decisions(TestCase):
    setUp = test_director_core.DirectorCore.setUp
    send = test_director_core.DirectorCore.send

    def test_scoped_read_only_and_reopened(self):
        self.send("/memory skynet решение Включить отчёт о продажах")
        self.send("/memory glasssound решение Отключить отчет о продажах")
        self.send("/memory skynet гипотеза Отключить отчёт о продажах")
        self.send("/memory skynet решение Отключить отчёт о расходах")
        self.assertNotIn("Противоречие", self.send("/memory skynet итог"))
        self.send("/memory skynet решение Отключить отчет о продажах.")
        rows = memory.records(self.store,42,"skynet")
        with patch.object(self.store,"now",side_effect=AssertionError):
            text = self.send("/memory skynet итог")
        for needle in ("Противоречие", "№6", "№1", "Telegram", "Уточни"):
            self.assertIn(needle, text.split("Решение №")[0])
        self.assertNotIn("Противоречие",self.send("/memory glasssound итог"))
        self.assertIn("Противоречие", self.send("/memory skynet найти включить отчет"))
        self.assertFalse(self.send("/memory skynet итог", owner=77))
        self.assertEqual(memory.records(self.store,42,"skynet"),rows)
        with closing(Store(self.path)) as reopened:
            self.assertEqual(memory.digest(reopened,42,"skynet"),text)
            self.assertNotIn("Противоречие",memory.digest(reopened,77,"skynet"))
        self.send("/memory skynet убрать 6")
        self.assertNotIn("Противоречие",self.send("/memory skynet итог"))
        self.assertIsNone(self.store.next_job())
        self.http.assert_not_called()

    def test_expiry_and_opposite_instructions(self):
        self.send("/memory skynet решение Публиковать отчёт до 2026-01-02")
        self.send("/memory skynet решение Не публиковать отчёт")
        with patch.object(Store,"today",return_value="2026-01-02"):
            self.assertIn("Противоречие",self.send("/memory skynet итог"))
        with patch.object(Store,"today",return_value="2026-01-03"):
            text=self.send("/memory skynet итог")
            self.assertIn("Истёк срок",text)
            self.assertNotIn("Противоречие",text)
            self.assertIn("Истёк срок",self.send("/memory skynet найти отчет 2026"))
            self.assertIn("Публиковать отчёт до 2026-01-02",text)

    def test_exact_conditions_and_duplicate_agreement(self):
        for phrase in ("Разрешить выпуск при проверке", "Разрешить выпуск при проверке",
                       "Запретить выпуск без проверки", "Запретить выпуск при проверке до 2026-02-31"):
            self.send("/memory skynet решение "+phrase)
        text=self.send("/memory skynet итог")
        self.assertNotIn("Противоречие",text)
        self.assertIn("Проверь дату",text)
        self.send("/memory skynet решение Запретить выпуск при проверке")
        self.assertIn("Противоречие",self.send("/memory skynet итог"))
