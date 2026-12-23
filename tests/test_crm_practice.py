import unittest
from unittest.mock import patch

from pilots.crm_practice import course, exam
from skynet_runtime.skill_cycle import cases, score


class CRMPractice(unittest.TestCase):
    def test_equal_totals_need_different_lessons(self):
        old = list(cases(42, False))
        self.assertEqual([len(score(p, old)) for p in (3, 5, 6)], [11, 11, 11])
        for profile, topic in ((3, "order"), (5, "headers"), (6, "delimiter")):
            with self.subTest(profile=profile):
                lesson, = course(profile)
                self.assertEqual(lesson["focus"], (topic,))
                self.assertEqual(lesson["affected"], 4)
                task = [(lesson["csv"].encode(), lesson["expected"])]
                self.assertEqual(score(profile, task), set())
                self.assertEqual(score(7, task), {0})

    def test_distinguish_root_causes_from_combinations(self):
        self.assertEqual([row["focus"] for row in course(0)],
                         [("delimiter",), ("headers",), ("order",)])
        self.assertEqual(course(7), [])
        with patch("pilots.crm_practice.score", return_value={0, 1, 2, 3, 4, 6}):
            lesson, = course(7)
            self.assertEqual(lesson["focus"], ("delimiter", "order"))
            self.assertEqual(lesson["affected"], 2)
        with patch("pilots.crm_practice.score", return_value=set()):
            lesson, = course(7)
            self.assertEqual((lesson["focus"], lesson["affected"]), (("basic",), 8))

    def test_exam_has_its_own_labels_and_rows(self):
        training = {row["csv"].encode() for p in range(8) for row in course(p)}
        with patch("pilots.crm_practice.score", wraps=score) as grader:
            self.assertEqual(exam(7), {"passed": 8, "total": 8, "failed": []})
            _, tasks = grader.call_args.args
            self.assertTrue(training.isdisjoint(raw for raw, _ in tasks))
            self.assertEqual(sum(key is None for _, key in tasks), 2)
        self.assertEqual(exam(5)["failed"], ["headers", "mixed"])
        self.assertEqual(exam(3)["failed"], ["order", "mixed", "quoted"])
        self.assertTrue(all(exam(p)["failed"] for p in range(7)))

    def test_rejecting_everything_cannot_pass(self):
        with patch("skynet_runtime.skill_cycle.audit", side_effect=ValueError):
            self.assertEqual(exam(7)["passed"], 2)
        with patch("skynet_runtime.skill_cycle.normalize", side_effect=lambda raw, _: raw), \
                patch("skynet_runtime.skill_cycle.audit", return_value="record;checks\n1;ok\n"):
            self.assertIn("extra_cell", exam(7)["failed"])
            self.assertIn("duplicate_header", exam(7)["failed"])

    def test_only_known_profiles(self):
        for value in (True, -1, 8, 1.0, "7", {}, None):
            for fn in (course, exam):
                with self.assertRaises(ValueError):
                    fn(value)
