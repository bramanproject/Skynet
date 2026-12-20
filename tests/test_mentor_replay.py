import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from skynet_runtime import learning, skill_review
from skynet_runtime.config import Settings
from skynet_runtime.store import Store


class Replay(unittest.TestCase):
    def test_blind_replay_across_tracks_and_recovery(self):
        day = datetime(2026,12,17,tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{},clear=True):
            settings = Settings.from_env()
            db = Store(Path(tmp)/"db")
            try:
                keys = ["dialogue-output","queue-recovery","invoice-check","order-screen"]
                for i, stable in enumerate((set(keys[:2]),set(keys[2:]))):
                    now = day+timedelta(days=i)
                    visits = {}
                    def fixture(key, seed):
                        if key not in keys:
                            return True
                        visits[key] = visits.get(key,0)+1
                        if i==0:
                            return False
                        return visits[key]>1 and key not in stable
                    with patch.object(learning,"exercise",side_effect=fixture):
                        learning.update(db,settings,now)
                        self.assertFalse(learning.update(db,settings,now))
                    self.assertEqual(visits,dict.fromkeys(keys,1+i))
                state = db.learning_snapshot()
                plan = skill_review.plan(state["mentor"])
                self.assertEqual(plan,{k:"compare" if k in stable else "reproduce" for k in keys})
                self.assertEqual(list(plan.values()).count("reproduce"),2)
                self.assertEqual(state["mentor"],skill_review.packet(state,learning.SKILLS))
                self.assertFalse(db.usage_today()[0])
                learning.update(db,settings,day+timedelta(days=2))
                self.assertEqual(db.learning_snapshot()["mentor"]["issues"],[])
                self.assertEqual(db.learning_snapshot()["replay"],{})
            finally:
                db.close()

    def test_exception_is_not_a_confirmed_reproduction(self):
        def broken(*args):
            raise OSError("sensitive")
        request = {"issues":[{"skill":"director-control"}]}
        outcome = skill_review.replay(request,broken,17)
        self.assertEqual(outcome,{"director-control":"unknown"})
        self.assertNotIn("sensitive",str(outcome))
        uncertain = set()
        skill_review.examine(broken,17,uncertain=uncertain)
        self.assertEqual(skill_review.replay(request,lambda *_:False,17,uncertain),outcome)

    def test_owner_changes_after_restart_and_decision(self):
        import json
        from skynet_runtime import agenda
        day = datetime(2026, 12, 17, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            path = Path(tmp)/"db"
            file = Path(tmp)/"agenda.json"
            settings = Settings.from_env()
            keys = ("dialogue-output", "crm-csv", "order-margin")

            def exercise(key, seed):
                return key not in keys

            with patch.object(agenda, "FILE", file), patch.object(learning, "exercise", exercise):
                db = Store(path)
                try:
                    for i in range(2):
                        learning.update(db, settings, day+timedelta(days=i))
                    original = db.learning_snapshot()
                    saved = learning.priority(db)
                    db.save_review(42, original["day"], saved)
                    with db.db:
                        db.db.execute("UPDATE capability_proposals SET status='rejected' "
                                      "WHERE capability_id='repair-dialogue-output'")
                finally:
                    db.close()

                for choices, expected in [({"desk":"long"}, keys[2]), ({"sales":"long"}, keys[1])]:
                    file.write_text(json.dumps({"priorities":choices}), encoding="utf-8")
                    db = Store(path)
                    try:
                        now = day + timedelta(days=1)
                        with patch.object(learning, "exercise", side_effect=AssertionError) as check:
                            learning.update(db, settings, now)
                            self.assertFalse(learning.update(db, settings, now))
                            check.assert_not_called()
                        state = db.learning_snapshot()
                        self.assertEqual(original["history"], state["history"])
                        self.assertEqual(original["replay"], state["replay"])
                        self.assertEqual(state["actions"]["repair-dialogue-output"], "decided")
                        self.assertIn(learning.SKILLS[expected][0], learning.priority(db))
                        self.assertEqual(db.latest_review(42)["report"], saved)
                        report = state["mentor"]
                        self.assertEqual(report, skill_review.packet(state, learning.SKILLS))
                        self.assertEqual({r["skill"] for r in report["issues"]}, set(keys[1:]))
                        self.assertEqual(report["issues"][0]["skill"], expected)
                        self.assertNotIn(keys[0], str(report))
                        if expected == keys[2]:
                            case = report["case"]
                            self.assertNotEqual(case, original["mentor"]["case"])
                        else:
                            self.assertEqual(case, report["case"])
                    finally:
                        db.close()

    def test_packet_error_rolls_back_new_proposal_and_snapshot(self):
        day = datetime(2026, 12, 17, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            db = Store(Path(tmp)/"db")
            settings = Settings.from_env()
            try:
                def fail_after_decision(state, *args, **kwargs):
                    if "actions" in state:
                        self.assertEqual(state["actions"]["repair-order-margin"], "backlog")
                        raise ValueError("packet failed")
                    return packet(state, *args, **kwargs)

                packet = skill_review.packet
                with patch.object(learning, "exercise", lambda key, seed: key != "order-margin"):
                    learning.update(db, settings, day)
                    before = db.learning_snapshot()
                    tomorrow = day + timedelta(days=1)
                    with patch.object(skill_review, "packet", fail_after_decision):
                        with self.assertRaisesRegex(ValueError, "packet failed"):
                            learning.update(db, settings, tomorrow)
                    self.assertEqual(before, db.learning_snapshot())
                    self.assertEqual([], db.list_capability_proposals())
                    self.assertTrue(learning.update(db, settings, tomorrow))
                    self.assertEqual(1, len(db.list_capability_proposals()))
                    self.assertFalse(learning.update(db, settings, tomorrow))
            finally:
                db.close()
