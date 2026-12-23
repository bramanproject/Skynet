import unittest
from unittest.mock import patch

from skynet_runtime import learning, skill_review as review


class FailureTests(unittest.TestCase):
    key = "dialogue-routing"

    def state(self, first, second):
        def row(day, code):
            return dict(day=day, checks={self.key: False}, failures={self.key: code},
                        versions={self.key: learning.SKILLS[self.key][1]})
        return dict(row("2026-12-20", second), history=[row("2026-12-19", first)])

    def test_cause_changes_and_recovery(self):
        current = self.state("file-name", "path-boundary")
        self.assertFalse(review.packet(current, learning.SKILLS)["issues"])
        current["history"][0]["failures"] = current["failures"]
        report = review.packet(current, learning.SKILLS)
        self.assertEqual(report["conditions"], {self.key: "path-boundary"})
        other = review.packet(self.state("file-name", "file-name"), learning.SKILLS)
        self.assertNotEqual(report["case"], other["case"])
        current["checks"][self.key] = True
        self.assertFalse(review.packet(current, learning.SKILLS)["issues"])

    def test_different_replay_does_not_confirm(self):
        report = review.packet(self.state("file-name", "file-name"), learning.SKILLS)
        with patch("skynet_runtime.director_core.code_question", return_value="module_2.py"):
            self.assertEqual(review.replay(report, learning.exercise, 0)[self.key], "unknown")
        with patch("skynet_runtime.director_core.code_question", return_value=None):
            self.assertEqual(review.replay(report, learning.exercise, 0)[self.key], "failed")

    def test_isolated_codes(self):
        failures = {}
        def run(key, seed):
            if key == self.key:
                return review.condition("file-name", False)
            if key == "director-control":
                raise ValueError("secret")
            return False
        review.examine(run, 1, failures=failures)
        self.assertEqual(failures, {self.key: "file-name", "director-control": "unavailable"})
