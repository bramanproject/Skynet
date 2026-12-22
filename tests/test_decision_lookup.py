import unittest

from skynet_runtime.decision_lookup import locate


def note(number, text, **changes):
    return dict(dict(id=number, text=text, created="2026-12-22T09:00:00+00:00",
                     source="owner-telegram", kind="решение"), **changes)


class DecisionLookup(unittest.TestCase):
    def setUp(self):
        self.rows = [note(4, "Перед выпуском проверить резервную копию."),
                     note(7, "Убирать повторы email при импорте CSV."),
                     note(9, "Повторы адресов при импорте таблицы.", kind="гипотеза")]
        self.snapshots = {"project-memory:v1:42:skynet": self.rows}

    def find(self, query):
        return locate(self.snapshots, 42, "skynet", query)

    def test_paraphrases_return_only_provenance(self):
        for query, number in (("Как решили проверять бэкап перед релизом?", 4),
                              ("Дубли почты при загрузке CSV", 7)):
            self.assertEqual(self.find(query), dict(id=number, source="owner-telegram",
                                                    created="2026-12-22T09:00:00+00:00"))

    def test_other_project_and_owner_cannot_supply_a_missing_answer(self):
        other = [note(21, "Проверка суммы при импорте CSV")]
        self.snapshots["project-memory:v1:42:продажи"] = other
        self.snapshots["project-memory:v1:43:skynet"] = other
        query = "сверка суммы при загрузке CSV"
        self.assertIsNone(self.find(query))
        self.assertEqual(locate(self.snapshots, 42, "продажи", query)["id"], 21)
        self.assertIsNone(locate(self.snapshots, True, "продажи", query))

    def test_newest_is_not_a_tiebreaker_and_deletion_is_observed(self):
        self.rows.append(note(12, "Перед выпуском не проверять бэкап"))
        self.assertIsNone(self.find("проверка бэкапа перед выпуском"))
        self.rows.pop()
        self.assertEqual(self.find("резервная копия перед выпуском")["id"], 4)
        self.rows.clear()
        self.assertIsNone(self.find("резервная копия перед выпуском"))

    def test_unrelated_or_underspecified_query_and_unknown_qualifier(self):
        for query in ("", "как решили", "повторы", "публикация песни", "бэкап после релиза",
                      "дубли адресов", "повторы email сотрудников", "загрузка таблицы 2025"):
            self.assertIsNone(self.find(query))

    def test_untrusted_fields_cannot_enter_reference(self):
        for bad in (dict(id=True), dict(source="PRIVATE"), dict(created="PRIVATE"),
                    dict(kind="факт"), dict(text=None)):
            self.rows[:] = [dict(note(1, "дубли почты"), **bad)]
            self.assertIsNone(self.find("дубли почты"))

    def test_refuse_id_collisions_even_if_only_one_title_matches(self):
        self.rows.append(note(4, "Другой текст"))
        self.assertIsNone(self.find("проверить бэкап"))
