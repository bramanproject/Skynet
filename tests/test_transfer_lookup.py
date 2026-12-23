from copy import deepcopy
import unittest
from unittest.mock import patch

from pilots.transfer_lookup import diagnose, locate_transfer


SCOPE = "project-memory:v1:7:медиа"
QUERY = "Перенести макет из папки 07 в папку 12"


def note(text, number=19):
    return dict(id=number, source="owner-telegram", created="2026-10-01T10:00:00+00:00",
                kind="решение", text=text)


class TransferLookup(unittest.TestCase):
    def test_existing_search_loses_direction_negation_and_conditions(self):
        for text in ("Перенести макет из папки 12 в папку 07",
                     "Не " + QUERY, QUERY + " после сверки"):
            snapshot = {SCOPE: [note(text)]}
            self.assertIsNone(locate_transfer(snapshot, 7, "медиа", QUERY))

    def test_generated_diagnosis_is_specific_and_redacted(self):
        # Simulate the old unordered search so a future core fix can also pass.
        def unordered(snapshots, owner, project, query):
            rows = snapshots[SCOPE]
            terms = set(query.casefold().split())
            if len(rows) == 1 and terms <= set(rows[0]["text"].casefold().rstrip(".").split()):
                return {"id": 1}
            return None

        with patch("pilots.transfer_lookup.locate", unordered):
            original = diagnose()
        self.assertEqual(original["state"], "gap")
        self.assertEqual(original["step"], 13)
        self.assertEqual((original["checks"], original["missed"]), (54, 27))
        self.assertEqual(set(original["failures"]), {"reverse", "negation", "condition"})
        self.assertTrue(all(original[key] for key in
                            ("goal", "inputs", "output", "acceptance", "rollback")))
        self.assertNotIn("перенести макет", str(original).casefold())
        self.assertNotIn("owner-telegram", str(original))
        checked = diagnose(guarded=True)
        self.assertEqual(checked["checks"], original["checks"])
        self.assertEqual(checked["state"], "available")
        self.assertEqual(checked["failures"], ())
        self.assertEqual(checked["missed"], 0)

    def test_only_a_pointer_without_mutating_inputs(self):
        snapshot = {SCOPE: [note(QUERY.upper() + ".")]}
        before = deepcopy(snapshot)
        result = locate_transfer(snapshot, 7, "медиа", "Найди решение   " + QUERY)
        self.assertEqual(result, dict(id=19, source="owner-telegram",
                                      created="2026-10-01T10:00:00+00:00"))
        self.assertEqual(snapshot, before)
        for owner, project in ((8, "медиа"), (True, "медиа"), (7, "продажи")):
            self.assertIsNone(locate_transfer(snapshot, owner, project, QUERY))

    def test_no_broadening_of_ambiguous_or_invalid_references(self):
        for rows in ([note(QUERY), note(QUERY, 20)],
                     [note(QUERY), note("Другая запись")],
                     [note(QUERY), note("Не " + QUERY, 20)],
                     [dict(note(QUERY), source="other")],
                     [dict(note(QUERY), created="invalid")]):
            self.assertIsNone(locate_transfer({SCOPE: rows}, 7, "медиа", QUERY))

    def test_refuse_out_of_scope_even_on_exact_match(self):
        for query in ("Не " + QUERY, QUERY + " если готово", QUERY.replace("07", "12"),
                      QUERY.replace("07", "٠٧"), QUERY + " дважды", "Проверить макет"):
            self.assertIsNone(locate_transfer({SCOPE: [note(query)]}, 7, "медиа", query))
