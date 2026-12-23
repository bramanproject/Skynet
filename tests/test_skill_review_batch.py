import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from skynet_runtime.learning import SKILLS
from skynet_runtime.skill_review import rehearse
from skynet_runtime.store import Store


class MentorBatchTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "store.db"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        row = dict(checks={k: k not in ("crm-csv", "order-margin") for k in SKILLS},
                   versions={k: v[1] for k, v in SKILLS.items()})
        snapshot = dict(row, day="2026-12-20", history=[dict(row, day="2026-12-19")])
        with self.store.db:
            self.store.db.execute("INSERT OR REPLACE INTO settings VALUES('learning:v1',?)",
                                  (json.dumps(snapshot),))
        self.a = dict(skill="crm-csv", recommendation="compare")
        self.b = dict(skill="order-margin", recommendation="reproduce")

    def test_partial_duplicate_unknown_and_extra_fields_do_not_close_case(self):
        for rows in ([self.a], [self.a, self.a], [self.a, dict(self.b, skill="other")],
                     [self.a, dict(self.b, code="x")], [self.a, dict(self.b, recommendation="run")],
                     None, [self.a, dict(self.b, skill=[])]):
            self.assertEqual(rehearse(self.store, lambda p: dict(case=p["case"], answers=rows)),
                             "rejected")
        self.assertEqual(rehearse(self.store, lambda p: dict(case=p["case"], **self.a)), "rejected")
        self.assertEqual(rehearse(self.store, lambda p: dict(case=p["case"], answers=[
            self.a, dict(self.b, recommendation="abstain")])), "recorded")

    def test_concurrent_connections_commit_one_whole_batch(self):
        other = Store(self.path)
        self.addCleanup(other.close)
        ready = Barrier(2, timeout=5)
        def run(db):
            def review(packet):
                ready.wait()
                return dict(case=packet["case"], answers=[self.b, self.a])
            return rehearse(db, review)
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(list(pool.map(run, [self.store, other])), ["recorded", "duplicate"])
        saved = other.db.execute("SELECT value FROM settings WHERE key='skill-review-rehearsal:v1'")
        self.assertEqual(json.loads(saved.fetchone()[0])["answers"], [self.a, self.b])
        self.assertIsNone(other.next_job())
        self.assertEqual(other.usage_today(), (0, 0))

    def test_same_symptoms_different_causes(self):
        # Hidden fixture facts are unavailable to either policy. An existing
        # reproducer calls for comparison, a missing one for reproduction.
        outcomes = [
            {"crm-csv": "compare", "order-margin": "reproduce"},  # saved CSV only
            {"crm-csv": "reproduce", "order-margin": "compare"},  # saved margin case only
        ]
        local = {"crm-csv": "reproduce", "order-margin": "reproduce"}
        self.assertEqual(rehearse(self.store, lambda p: dict(case=p["case"],
                         answers=[self.a, self.b])), "recorded")
        row = self.store.db.execute(
            "SELECT value FROM settings WHERE key='skill-review-rehearsal:v1'").fetchone()
        fake = {a["skill"]: a["recommendation"] for a in json.loads(row[0])["answers"]}
        def scores(policy):
            return [sum(policy[k] == v for k, v in target.items()) for target in outcomes]
        self.assertEqual(scores(local), [1, 1])
        self.assertEqual(scores(fake), [2, 0])
