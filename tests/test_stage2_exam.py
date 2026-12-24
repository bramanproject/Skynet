"""Frozen, independent score exercise. Historical receipt, not authority to deploy."""
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from pilots.quantity_rule import discover, encode, replay
from pilots.rule_rollout import current, initialize, stage, finish

ROOT = Path(__file__).resolve().parent / "exam50"


def labelled(rows):
    return [(dict(zip("ABCDE", r)), r[-1]) for r in rows]


class ScoreExam(unittest.TestCase):
    def test_frozen_candidate_with_external_exam(self):
        src = json.loads((ROOT / "training.json").read_text(encoding="utf-8"))
        training = labelled(src["training"])
        control = labelled(src["control"])
        rule = encode(discover(training, control))
        self.assertEqual(rule, (ROOT / "candidate.q1").read_text(encoding="ascii"))
        exam = json.loads((ROOT / "exam.json").read_text(encoding="utf-8"))
        self.assertEqual(exam["approval"], "pass")
        approval = (exam["sha"], exam["digest"])
        self.assertEqual(hashlib.sha256(rule.encode()).hexdigest(), approval[1])
        checks = labelled(exam["holdout"])
        self.assertFalse({tuple(x.values()) for x, _ in training + control} &
                         {tuple(x.values()) for x, _ in checks})
        recovery = labelled([[2, 3, 4, 1, 3, 8], [3, 1, 2, 2, 2, 6]])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trial.db"
            db = sqlite3.connect(path)
            try:
                initialize(db, "a666e997fdb501956ab0cb483bff78d5d57a6177", "Q1:ABCDE:+AC", recovery)
                base = current(db)
                self.assertEqual(stage(db, base, approval[0], rule, approved=approval,
                                       smoke=control, recovery=recovery), "staged")
            finally:
                db.close()
            db = sqlite3.connect(path)
            try:
                for _ in range(2):
                    self.assertEqual(finish(db, base, approval[0], approved=approval,
                                            checks=checks, recovery=recovery), "promoted")
                self.assertEqual(current(db).generation, 1)
                actual, = db.execute("SELECT record FROM rule_slot").fetchone()
                score = replay(actual, checks).rule
                for row, expected in checks:
                    self.assertEqual(score(row), expected)
                self.assertEqual(score(dict(A=6, B=2, C=7, D=4, E=11)), 45)
            finally:
                db.close()

    def test_rollout_and_exam_require_verified_predecessors(self):
        from skynet_runtime import audit
        evidence = dict.fromkeys(range(1, 51), True)
        self.assertIn(50, audit.consistent(evidence))
        for missing in (47, 48, 49):
            partial = evidence.copy()
            del partial[missing]
            result = audit.consistent(partial)
            self.assertNotIn(49, result)
            self.assertNotIn(50, result)
        self.assertIn(49, audit.consistent(dict.fromkeys(range(1, 50), True)))
