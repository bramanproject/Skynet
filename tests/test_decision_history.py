from copy import deepcopy
from itertools import product
import re
import unittest

from pilots.decision_history import summarize
from skynet_runtime.decision_lookup import locate


SCOPE = "project-memory:v1:7:медиа"


def note(number, **fields):
    row = dict(id=number, kind="решение", text=f"Макет афиши вариант {number}",
               source="owner-telegram", created=f"2026-10-{number:02d}T12:00:00+00:00")
    row.update(fields)
    return row


class DecisionHistory(unittest.TestCase):
    def test_explicit_revisions_preserve_every_reference_without_resolving_search(self):
        snapshots = {SCOPE: [note(3, replaces=2), note(1), note(2, replaces=1)]}
        before = deepcopy(snapshots)
        self.assertIsNone(locate(snapshots, 7, "медиа", "макет афиши"))
        self.assertEqual(summarize(snapshots, 7, "медиа"), ("№1 → №2 → №3",))
        self.assertEqual(snapshots, before)
        self.assertIsNone(locate(snapshots, 7, "медиа", "макет афиши"))

    def test_forks_show_both_branches_and_never_choose_a_winner(self):
        rows = [note(1), note(2, replaces=1), note(3, replaces=1),
                note(4, replaces=2), note(5, kind="факт"), note(6)]
        expected = ("№6", "Сверить варианты · №1 → (№2 → №4 | №3)")
        for order in (rows, rows[::-1]):
            self.assertEqual(summarize({SCOPE: order}, 7, "медиа"), expected)

    def test_scope_and_text_are_independent(self):
        snapshots = {SCOPE: [note(2, text="Заменяет №1"), note(1)],
                     "project-memory:v1:8:медиа": [note(7)],
                     "project-memory:v1:7:продажи": [note(8)]}
        self.assertEqual(summarize(snapshots, 7, "медиа"), ("№2", "№1"))
        self.assertEqual(summarize(snapshots, 8, "медиа"), ("№7",))
        self.assertEqual(summarize(snapshots, 7, "разработка"), ())
        for owner, project in ((True, "медиа"), (7, "медиа:8")):
            with self.assertRaises(ValueError):
                summarize(snapshots, owner, project)
        snapshots[SCOPE][0]["replaces"] = 7
        with self.assertRaises(ValueError):
            summarize(snapshots, 7, "медиа")

    def test_refuse_damaged_chains_without_echo(self):
        for rows in ([note(1, kind="unknown")], [note(1), note(1, kind="факт")], [note(1, replaces=1)],
                     [note(1, replaces=2), note(2, replaces=1)],
                     [note(1, kind="факт"), note(2, replaces=1)],
                     [note(1), note(2, replaces=True)], [note(1, replaces=None)],
                     [note(1, source="other")], [note(1, created="invalid")],
                     [note(1), note(2, replaces=1, created="2026-10-01T13:00:00+03:00")],
                     [note(i) for i in range(1, 12)]):
            with self.assertRaises(ValueError) as error:
                summarize({SCOPE: rows}, 7, "медиа")
            self.assertNotIn("Макет", str(error.exception))

    def test_full_snapshot_has_ten_references_in_one_line(self):
        rows = [note(1)] + [note(i, replaces=i-1) for i in range(2, 11)]
        line, = summarize({SCOPE: rows}, 7, "медиа")
        self.assertEqual(line.split(" → "), [f"№{i}" for i in range(1, 11)])

    def test_all_predecessor_choices_for_six_records(self):
        for parents in product(*(range(i) for i in range(1, 7))):
            rows = [note(i, replaces=parent) if parent else note(i)
                    for i, parent in enumerate(parents, 1)]
            lines = summarize({SCOPE: rows}, 7, "медиа")
            self.assertEqual(len(lines), parents.count(0))
            numbers = re.findall(r"№([0-9]+)", " ".join(lines))
            self.assertEqual(sorted(map(int, numbers)), list(range(1, 7)))
            self.assertEqual(lines, summarize({SCOPE: rows[::-1]}, 7, "медиа"))
            self.assertEqual(any("Сверить варианты" in line for line in lines),
                             any(parents.count(n) > 1 for n in range(1, 7)))
