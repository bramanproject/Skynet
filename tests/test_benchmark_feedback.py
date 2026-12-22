"""Audit 19. Compare manual answers without additional inference or history."""
import json
import unittest

from pilots.director_exam import CASES, VERSION
from skynet_runtime.quality import benchmark


def attempt(*wrong):
    return json.dumps([expected + int(index in wrong)
                       for index, (_, _, expected) in enumerate(CASES, 1)])


class Scores:
    def __init__(self):
        self.rows = {}
        self.writes = 0

    def director_scores(self, owner, version):
        return dict(self.rows.get((owner, version), {}))

    def save_director_score(self, owner, version, name, result):
        self.writes += 1
        self.rows.setdefault((owner, version), {})[name] = result


class BenchmarkFeedback(unittest.TestCase):
    def setUp(self):
        self.store = Scores()

    def test_same_total_can_hide_a_control_regression(self):
        benchmark(self.store, 1, "gpt " + attempt(4, 5))
        text = benchmark(self.store, 1, "GPT " + attempt(5, 10))
        self.assertIn("10/12", text)
        self.assertIn("Исправлены задания — 4.", text)
        self.assertIn("Новые ошибки — 10.", text)
        self.assertIn("риск, исключить из отбора", text)
        self.assertEqual(self.store.writes, 2)
        self.assertEqual(set(self.store.rows[1, VERSION]["gpt"]), {"errors", "scores", "total"})

    def test_compare_only_same_owner_version_and_label(self):
        benchmark(self.store, 1, "gpt " + attempt(2))
        benchmark(self.store, 2, "oss " + attempt(3))
        self.store.rows[1, "earlier"] = self.store.rows[2, VERSION]
        text = benchmark(self.store, 1, "oss " + attempt(7))
        self.assertNotIn("Исправлены задания", text)
        self.assertNotIn("Новые ошибки", text)
        self.assertNotIn("Общие ошибки", text)

    def test_shared_errors_require_all_current_labels(self):
        benchmark(self.store, 1, "gpt " + attempt(1, 4, 8))
        benchmark(self.store, 1, "oss " + attempt(4, 8))
        benchmark(self.store, 1, "haiku " + attempt(1, 4))
        text = benchmark(self.store, 1, "results")
        self.assertIn("Общие ошибки всех меток — 4.", text)
        self.assertNotIn("Новые ошибки", text)
        self.assertEqual(self.store.writes, 3)
        text = benchmark(self.store, 1, "oss " + attempt())
        self.assertNotIn("Общие ошибки", text)
        self.assertIn("Исправлены задания — 4, 8.", text)

    def test_invalid_or_repeated_submission(self):
        benchmark(self.store, 1, "gpt " + attempt())
        self.assertIn("Укажи", benchmark(self.store, 1, "gpt [true]"))
        self.assertEqual(self.store.writes, 1)
        text = benchmark(self.store, 1, "gpt " + attempt())
        self.assertNotIn("Исправлены задания", text)
        self.assertNotIn("Новые ошибки", text)
        self.assertNotIn("Общие ошибки", text)
