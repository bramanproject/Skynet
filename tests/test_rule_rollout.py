"""Bounded inventory exercise, synthetic revisions and separate review fixtures."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from pilots.quantity_rule import discover, encode, replay
from pilots.rule_rollout import current, finish, initialize, stage


def rows(*cases):
    return tuple((dict(zip("ABCDE", values)), expected) for *values, expected in cases)


# A shipments, B cartons, C units, D damaged, E reserved. Original skill returns A.
RECOVERY = rows((2, 1, 6, 0, 2, 2), (9, 3, 2, 4, 0, 9))
TRAIN = rows((2, 3, 5, 1, 4, 25), (3, 4, 2, 5, 3, 16), (3, 2, 7, 8, 1, 33))
CONTROL = rows((9, 7, 3, 2, 6, 181), (2, 8, 5, 3, 1, 76))
SMOKE = rows((4, 2, 3, 1, 0, 23), (5, 1, 4, 2, 0, 18))
HOLDOUT = rows((4, 7, 13, 9, 2, 353), (5, 1, 7, 1, 1, 33))
# Simulate a reviewer that missed reserved inventory, then a fresh review.
FIRST = ("b"*40, "2cc3f9983cdddd487335920982d3c7b9178f48377c406be5c50909cdfb6b80f6")
SECOND = ("c"*40, "281b5bb594f91af27dbc3a9d338296fa72f2bd3006e02e939b71de05d5f0a74a")
INCOMPLETE = "Q1:ABCDE:+ABC-D"


class Rollout(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "rehearsal.sqlite3"
        self.db = sqlite3.connect(self.path)
        self.addCleanup(lambda: self.db.close())
        initialize(self.db, "a"*40, "Q1:ABCDE:+A", RECOVERY)
        self.base = current(self.db)

    def reopen(self):
        self.db.close()
        self.db = sqlite3.connect(self.path)

    def stage(self, base, approved, record, sha=None):
        return stage(self.db, base, sha or approved[0], record, approved=approved,
                     smoke=SMOKE, recovery=RECOVERY)

    def finish(self, base, approved, checks=HOLDOUT):
        return finish(self.db, base, approved[0], approved=approved,
                      checks=checks, recovery=RECOVERY)

    def test_rollback_then_learn_review_and_deliver_once(self):
        self.db.execute("CREATE TABLE queue(id INTEGER PRIMARY KEY)")
        self.assertEqual(self.stage(self.base, FIRST, INCOMPLETE), "staged")
        with self.db:
            self.db.execute("INSERT INTO queue VALUES (7)")
        self.reopen()
        with self.assertRaises(ValueError):
            current(self.db)
        self.assertEqual(self.finish(self.base, FIRST), "rolled_back")
        self.reopen()
        restored = current(self.db)
        self.assertEqual(restored, replace(self.base, generation=1))
        self.assertEqual(self.db.execute("SELECT id FROM queue").fetchall(), [(7,)])
        old = replay(self.db.execute("SELECT record FROM rule_slot").fetchone()[0], RECOVERY)
        self.assertEqual(old.rule(TRAIN[0][0]), 2)
        candidate = encode(discover(TRAIN, CONTROL, previous=old.rule))
        with self.assertRaises(ValueError):
            self.stage(self.base, SECOND, candidate)
        self.assertEqual(self.stage(restored, SECOND, candidate), "staged")
        self.reopen()
        self.assertEqual(self.finish(restored, SECOND), "promoted")
        self.reopen()
        # Reconcile lost acknowledgements, even when the slot has since advanced.
        self.assertEqual(self.stage(self.base, FIRST, INCOMPLETE), "rolled_back")
        self.assertEqual(self.finish(restored, SECOND), "promoted")
        self.assertEqual(self.finish(self.base, FIRST), "rolled_back")
        self.assertEqual(current(self.db), type(self.base)(2, *SECOND))
        record, = self.db.execute("SELECT record FROM rule_slot").fetchone()
        self.assertEqual(replay(record, HOLDOUT).rule(dict(A=3,B=5,C=9,D=2,E=4)), 129)

    def test_reject_stale_review_or_changed_bytes_or_base(self):
        for approval, sha in ((FIRST, SECOND[0]), (SECOND, SECOND[0]),
                              ((FIRST[0][:8], FIRST[1]), FIRST[0][:8])):
            with self.assertRaises(ValueError):
                self.stage(self.base, approval, INCOMPLETE, sha)
        self.assertEqual(current(self.db), self.base)
        self.stage(self.base, FIRST, INCOMPLETE)
        with self.assertRaises(ValueError):
            self.finish(replace(self.base, generation=9), FIRST)
        self.assertEqual(self.finish(self.base, FIRST, None), "rolled_back")

    def test_lost_backup_never_exposes_unchecked_slot(self):
        self.stage(self.base, FIRST, INCOMPLETE)
        with self.db:
            self.db.execute("UPDATE rule_trials SET backup='Q1:ABCDE:+B'")
        with self.assertRaisesRegex(ValueError, "backup"):
            self.finish(self.base, FIRST)
        with self.assertRaises(ValueError):
            current(self.db)

    def test_actual_bytes_rechecked_even_if_behavior_passes(self):
        self.stage(self.base, FIRST, INCOMPLETE)
        with self.db:
            self.db.execute("UPDATE rule_slot SET record='Q1:ABCDE:+ABC-D-E'")
        self.assertEqual(self.finish(self.base, FIRST), "rolled_back")
        self.assertEqual(current(self.db), replace(self.base, generation=1))

    def test_concurrent_revision_or_state_change_stops_switch(self):
        self.stage(self.base, FIRST, INCOMPLETE)
        with self.assertRaises(ValueError):
            self.stage(self.base, SECOND, "Q1:ABCDE:+ABC-D-E")
        with self.db:
            self.db.execute("UPDATE rule_slot SET generation=3")
        with self.assertRaisesRegex(ValueError, "state changed"):
            self.finish(self.base, FIRST)

    def test_reused_smoke_input_rolls_back_even_when_reordered(self):
        self.stage(self.base, FIRST, INCOMPLETE)
        self.reopen()
        reused = [(dict(reversed(list(row.items()))), label) for row, label in reversed(SMOKE)]
        self.assertEqual(self.finish(self.base, FIRST, reused), "rolled_back")
        self.assertEqual(current(self.db), replace(self.base, generation=1))

    def test_one_repeated_effective_row_after_restart_is_enough_to_rollback(self):
        self.stage(self.base, FIRST, INCOMPLETE)
        self.db.execute("CREATE TABLE queue(id INTEGER PRIMARY KEY)")
        with self.db:
            self.db.execute("INSERT INTO queue VALUES (17)")
        self.reopen()
        # This rule ignores E. One row is new, the other reuses a known calculation.
        checks = rows((6, 2, 3, 1, 7, 35), (4, 2, 3, 1, 9, 23))
        self.assertEqual(self.finish(self.base, FIRST, checks), "rolled_back")
        self.reopen()
        self.assertEqual(self.finish(self.base, FIRST, checks), "rolled_back")
        self.assertEqual(current(self.db), replace(self.base, generation=1))
        self.assertEqual(self.db.execute("SELECT id FROM queue").fetchall(), [(17,)])

    def test_retry_requires_all_fields_but_exam_uses_only_rule_inputs(self):
        self.stage(self.base, FIRST, INCOMPLETE)
        self.reopen()

        def again(smoke):
            return stage(self.db, self.base, FIRST[0], INCOMPLETE, approved=FIRST,
                         smoke=smoke, recovery=RECOVERY)

        shuffled = [(dict(reversed(list(row.items()))), y) for row, y in reversed(SMOKE)]
        self.assertEqual(again(shuffled), "staged")
        shuffled[0][0]["E"] = 20
        with self.assertRaisesRegex(ValueError, "Changed smoke"):
            again(shuffled)
        # Equal outputs, genuinely different factors.
        checks = rows((2, 4, 3, 1, 0, 23), (4, 1, 5, 2, 0, 18))
        self.assertEqual(self.finish(self.base, FIRST, checks), "promoted")

    def test_smoke_identity_frozen_before_database_wait(self):
        batch = [(row.copy(), y) for row, y in SMOKE]
        def replace_row(statement):
            if statement.startswith("BEGIN"):
                batch[0][0].update(A=2, B=4)
        self.db.set_trace_callback(replace_row)
        try:
            stage(self.db, self.base, FIRST[0], INCOMPLETE, approved=FIRST,
                  smoke=batch, recovery=RECOVERY)
        finally:
            self.db.set_trace_callback(None)
        self.assertEqual(batch[0][0]["A"], 2)
        self.assertEqual(self.stage(self.base, FIRST, INCOMPLETE), "staged")

    def test_legacy_full_row_only_evidence_cannot_promote(self):
        self.stage(self.base, FIRST, INCOMPLETE)
        legacy = sorted(sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
                        for row, _ in SMOKE)
        with self.db:
            self.db.execute("UPDATE rule_trials SET smoke=?", (json.dumps(legacy),))
        self.reopen()
        with self.assertRaises(ValueError):
            self.stage(self.base, FIRST, INCOMPLETE)
        fresh = rows((8, 2, 3, 1, 5, 47), (3, 1, 5, 2, 7, 13))
        self.assertEqual(self.finish(self.base, FIRST, fresh), "rolled_back")
        self.assertEqual(current(self.db), replace(self.base, generation=1))

    def test_max_batch_uses_actual_columns_and_rejects_changed_receipt(self):
        # Only the middle column counts. An unrelated column changes in every row.
        candidate = "Q1:ABCDE:-C"
        approval = ("d"*40, sha256(candidate.encode()).hexdigest())
        smoke = rows(*((i, 5, i, 11, 12, -i) for i in range(64)))
        checks = rows(*((i+1, 6, i, 13, 14, -i) for i in range(64)))
        stage(self.db, self.base, approval[0], candidate, approved=approval,
              smoke=smoke, recovery=RECOVERY)
        self.reopen()
        self.assertEqual(self.finish(self.base, approval, checks), "rolled_back")
        restored = current(self.db)
        second = ("e"*40, approval[1])
        stage(self.db, restored, second[0], candidate, approved=second,
              smoke=smoke, recovery=RECOVERY)
        with self.db:
            self.db.execute("UPDATE rule_trials SET smoke=(SELECT smoke FROM rule_trials WHERE sha=?) "
                            "WHERE sha=?", (approval[0], second[0]))
        fresh = rows((2, 7, 64, 0, 3, -64), (1, 8, 65, 1, 2, -65))
        self.assertEqual(self.finish(restored, second, fresh), "rolled_back")
        third = ("f"*40, approval[1])
        restored = current(self.db)
        stage(self.db, restored, third[0], candidate, approved=third,
              smoke=smoke, recovery=RECOVERY)
        self.assertEqual(self.finish(restored, third, fresh), "promoted")
        with self.db:
            self.db.execute("UPDATE rule_trials SET smoke='[]' WHERE sha=?", (third[0],))
        with self.assertRaises(ValueError):
            self.finish(restored, third, fresh)
