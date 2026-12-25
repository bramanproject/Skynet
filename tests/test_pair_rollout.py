import sqlite3
import tempfile
from pathlib import Path
import unittest

from pilots.pair_rollout import init, live, stage, finish, fingerprint

OLD = ("Q1:AB:+A", "Q1:AB:+A")
PAIR = ("Q1:AB:+A+B", "Q1:AB:+AB")
SHA = "a"*40
APPROVED = (SHA, fingerprint(PAIR))
BASE = (0, OLD)


def cases(start, old=False):
    return [({"A":i,"B":2}, i if old else i+2, {"B":3}, i if old else (i+2)*3)
            for i in (start,start+1)]


class Bundle(unittest.TestCase):
    def reopen(self):
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"pair.sqlite"
        self.reopen()
        init(self.db, OLD, cases(1,True))
        self.db.execute("CREATE TABLE queue(id INTEGER)")
        self.assertEqual(stage(self.db,SHA,BASE,PAIR,APPROVED,cases(1)), "pending")
        with self.db:
            self.db.execute("INSERT INTO queue VALUES(4)")
        self.db.close()
        self.reopen()

    def complete(self, checks):
        return finish(self.db,SHA,PAIR,APPROVED,checks)

    def test_cancel_survives_retry_and_restart(self):
        self.assertEqual(self.complete(None),"cancelled")
        self.db.close()
        self.reopen()
        self.assertEqual(self.complete(cases(6)),"cancelled")
        self.assertEqual(live(self.db),BASE)
        self.assertEqual(self.db.execute("SELECT id FROM queue").fetchall(),[(4,)])

    def test_failure_after_live_update_is_atomic(self):
        self.db.execute("CREATE TRIGGER interrupt BEFORE UPDATE ON pair_trial BEGIN SELECT RAISE(ABORT,'stop'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.complete(cases(6))
        self.db.close()
        self.reopen()
        self.assertEqual(live(self.db),BASE)
        self.db.execute("DROP TRIGGER interrupt")
        self.assertEqual(self.complete(cases(6)),"promoted")
        self.assertEqual(self.complete(None),"promoted")
        self.assertEqual(live(self.db),(1,PAIR))

    def test_downstream_failure_never_publishes_first(self):
        bad = cases(5)
        bad[0] = (*bad[0][:3], 999)
        self.assertEqual(self.complete(bad),"rejected")
        self.assertEqual(live(self.db),BASE)

    def test_stale_or_repeated(self):
        with self.assertRaises(ValueError):
            finish(self.db,SHA,OLD,APPROVED,cases(4))
        self.assertEqual(self.complete(cases(2)),"rejected")
        self.assertEqual(live(self.db),BASE)

    def test_parallel_candidate_cannot_replace_new_generation(self):
        other = "b"*40
        receipt = (other,APPROVED[1])
        stage(self.db,other,BASE,PAIR,receipt,cases(1))
        self.complete(cases(5))
        with self.assertRaises(ValueError):
            finish(self.db,other,PAIR,receipt,cases(7))
