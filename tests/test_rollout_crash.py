"""Restart exercise. Kill only the isolated worker after committed boundaries."""
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from pilots import rule_rollout as slot
from test_rule_rollout import FIRST, SECOND

WORKER = """
import os
import sqlite3
import sys
sys.path.insert(0, 'tests')
from test_rule_rollout import FIRST, SECOND, INCOMPLETE, TRAIN, CONTROL, SMOKE, RECOVERY, HOLDOUT
from pilots import rule_rollout as slot
from pilots.quantity_rule import discover, encode
db = sqlite3.connect(sys.argv[1])
phase = sys.argv[2]
initial = slot.Snapshot(0, "a"*40, slot.digest("Q1:ABCDE:+A"))
restored = slot.Snapshot(1, initial.sha, initial.digest)
if phase == 'install':
    slot.initialize(db, initial.sha, "Q1:ABCDE:+A", RECOVERY)
    db.execute("CREATE TABLE jobs(id INTEGER PRIMARY KEY, state TEXT)")
    slot.stage(db, initial, FIRST[0], INCOMPLETE, approved=FIRST, smoke=SMOKE, recovery=RECOVERY)
    with db:
        db.execute("INSERT INTO jobs VALUES (7,'waiting')")
elif phase == 'rollback':
    slot.finish(db, initial, FIRST[0], approved=FIRST, checks=HOLDOUT, recovery=RECOVERY)
elif phase == 'retry':
    slot.finish(db, initial, FIRST[0], approved=FIRST, checks=HOLDOUT, recovery=RECOVERY)
    candidate = encode(discover(TRAIN, CONTROL))
    slot.stage(db, restored, SECOND[0], candidate, approved=SECOND, smoke=SMOKE, recovery=RECOVERY)
elif phase == 'promote':
    slot.finish(db, restored, SECOND[0], approved=SECOND, checks=HOLDOUT, recovery=RECOVERY)
else:
    raise ValueError("unknown phase")
os._exit(23)
"""


class Recovery(unittest.TestCase):
    def test_lost_ack_at_each_commit_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "isolated.db"
            for phase in ("install", "rollback", "retry", "promote", "promote"):
                result = subprocess.run([sys.executable, "-B", "-c", WORKER, str(path), phase],
                                        cwd=Path(__file__).resolve().parents[1], timeout=20)
                self.assertEqual(result.returncode, 23)
                db = sqlite3.connect(path)
                try:
                    self.assertEqual(db.execute("SELECT * FROM jobs").fetchall(), [(7, "waiting")])
                    if phase in ("install", "retry"):
                        with self.assertRaises(ValueError):
                            slot.current(db)
                    elif phase == "rollback":
                        self.assertEqual(slot.current(db).sha, "a"*40)
                    else:
                        self.assertEqual(slot.current(db), slot.Snapshot(2, *SECOND))
                        self.assertEqual(dict(db.execute("SELECT sha,status FROM rule_trials")),
                                         {FIRST[0]: "rolled_back", SECOND[0]: "promoted"})
                finally:
                    db.close()
