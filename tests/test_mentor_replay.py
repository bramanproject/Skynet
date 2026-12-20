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
