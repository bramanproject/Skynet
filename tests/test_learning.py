import os
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, patch

from skynet_runtime import learning as learn
from skynet_runtime.config import Settings
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot

NOW = datetime(2026,12,19,tzinfo=timezone.utc)
GAP = "market-authorized-access"


class LearningTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"db"
        self.db = Store(self.path)
        self.addCleanup(self.db.close)
        with patch.dict(os.environ,{"TELEGRAM_ALLOWED_USER_IDS":"42","TELEGRAM_BOT_TOKEN":"test",
                "SKYNET_PROJECT_FEED":"1","SKYNET_EXTRA_PROJECT_FEEDS":"wl,dev,contract,him"},clear=True):
            self.s = Settings.from_env()

    def tick(self,day=0):
        return learn.update(self.db,self.s,NOW+timedelta(days=day))

    def block(self,*keys,reason="denied"):
        for key in keys:
            self.db.update_market(lambda state:state.update(status="blocked",blocked=True,
                reason=reason,detail="private customer text") or True,key)

    def test_concurrent_skill_tracks_with_isolated_failure(self):
        from threading import Barrier, get_ident
        from skynet_runtime import skill_review
        barrier = Barrier(3, timeout=4)
        workers = set()
        starts = {group[0] for group in list(skill_review.TRACKS.values())[:3]}
        def exercise(key, seed):
            if key in starts:
                workers.add(get_ident())
                barrier.wait()
            if key == "dialogue-routing":
                raise ValueError("private detail")
            return True
        with patch.object(learn,"exercise",side_effect=exercise):
            self.tick()
        result = self.db.learning_snapshot()
        self.assertEqual(len(workers),3)
        keys = [k for group in skill_review.TRACKS.values() for k in group]
        self.assertCountEqual(keys,list(learn.SKILLS))
        self.assertEqual(result["checks"],{k:k!="dialogue-routing" for k in keys})
        self.assertNotIn("private detail",str(result))
        self.assertFalse(result["mentor"]["issues"])

    def test_local_mentor_packet_persists_then_clears(self):
        from skynet_runtime import skill_review
        with patch.object(learn,"exercise",side_effect=lambda k,s:k!="director-control"):
            self.tick()
            self.assertFalse(self.tick())
            self.assertFalse(self.db.learning_snapshot()["mentor"]["issues"])
            self.tick(1)
        other = Store(self.path)
        self.addCleanup(other.close)
        state = other.learning_snapshot()
        self.assertEqual(state["mentor"]["issues"],[dict(track="director",skill="director-control",
                         days=2,version=learn.SKILLS["director-control"][1])])
        bot = TelegramBot(self.s,other)
        bot.send = Mock()
        bot._handle({"message":{"message_id":44,"text":"/mentor","from":{"id":42},
                                "chat":{"id":42,"type":"private"}}})
        self.assertIn("Управление мастерской",bot.send.call_args.args[1])
        self.assertIsNone(other.next_job())
        self.assertEqual(other.usage_today(),(0,0))
        old = state["history"][-1]
        old["day"] = "2026-12-01"
        self.assertFalse(skill_review.packet(state, learn.SKILLS)["issues"])
        old["day"] = "2026-12-19"
        old["versions"]["director-control"] = "previous"
        self.assertFalse(skill_review.packet(state, learn.SKILLS)["issues"])
        self.tick(2)
        self.assertFalse(other.learning_snapshot()["mentor"]["issues"])

    def test_offline_mentor_rehearsal_stale_replies_and_restart(self):
        from skynet_runtime.skill_review import rehearse
        def incident(day):
            with patch.object(learn,"exercise",side_effect=lambda k,s:k!="director-control"):
                self.tick(day)
                self.tick(day+1)
            return self.db.learning_snapshot()["mentor"]["case"]
        first = incident(0)
        reply = dict(case=first,skill="director-control",recommendation="compare")
        for error, status in ((TimeoutError(),"timeout"),(OSError(),"unavailable")):
            fake = Mock(side_effect=error)
            self.assertEqual(rehearse(self.db,fake),status)
            fake.assert_called_once()
        for invalid in (None,dict(reply,skill="order-margin"),dict(reply,command="run"),
                        dict(reply,recommendation="execute")):
            self.assertEqual(rehearse(self.db,lambda _:invalid),"rejected")
        def recover(request):
            self.tick(2)
            return reply
        self.assertEqual(rehearse(self.db,recover),"stale")
        self.assertEqual(rehearse(self.db,None),"clear")
        second = incident(3)
        self.assertNotEqual(first,second)
        self.assertEqual(rehearse(self.db,lambda _:reply),"rejected")
        fake = Mock(return_value=dict(reply,case=second))
        self.assertEqual(rehearse(self.db,fake),"recorded")
        other = Store(self.path)
        self.addCleanup(other.close)
        self.assertEqual(rehearse(other,fake),"duplicate")
        fake.assert_called_once()
        self.assertIsNone(other.next_job())
        self.assertEqual(other.usage_today(),(0,0))

    def test_repair_evidence_matches_mentor_after_missing_day(self):
        with patch("skynet_runtime.director.estimate",return_value="wrong"):
            self.tick()
            self.tick(2)
            state = self.db.learning_snapshot()
            self.assertEqual(state["mentor"]["issues"],[])
            self.assertEqual(state["evidence"]["repair-order-margin"],["2026-12-21"])
            self.assertEqual(self.db.list_capability_proposals(),[])
            self.tick(3)
            state = self.db.learning_snapshot()
            self.assertEqual(state["mentor"]["conditions"],{"order-margin":"margin-net"})
            self.assertEqual(state["mentor"]["issues"][0]["days"],2)
            self.assertEqual(len(self.db.list_capability_proposals()),1)
        self.tick(4)
        self.assertNotIn("repair-order-margin",self.db.learning_snapshot()["evidence"])

    def test_different_screen_errors_do_not_escalate_together(self):
        normal = learn.local
        def corrupt(fragment):
            return lambda text: ("wrong",) if fragment in text else normal(text)
        with patch.object(learn,"local",side_effect=corrupt("закрыт")):
            self.tick()
        with patch.object(learn,"local",side_effect=corrupt("залог")):
            self.tick(1)
            self.assertFalse(self.db.learning_snapshot()["mentor"]["issues"])
            self.assertFalse(self.db.list_capability_proposals())
            self.tick(2)
        report = self.db.learning_snapshot()["mentor"]
        self.assertEqual(report["conditions"],{"order-screen":"screen-deposit"})
        self.assertEqual(report["replay"],{"order-screen":"failed"})
        from skynet_runtime.skill_review import replay
        with patch.object(learn,"local",side_effect=corrupt("закрыт")):
            self.assertEqual(replay(report, learn.exercise, 123),{"order-screen":"unknown"})

    def test_local_restart_and_stale_writer(self):
        with patch("socket.socket",side_effect=AssertionError):
            self.assertTrue(self.tick())
        self.assertEqual(self.db.learning_snapshot()["checks"],dict.fromkeys(learn.SKILLS,True))
        self.assertFalse(self.db.apply_learning({}, {}, {}, {}))
        db = Store(self.path)
        self.addCleanup(db.close)
        with patch.object(learn,"exercise") as exercise:
            self.assertFalse(learn.update(db,self.s,NOW))
            exercise.assert_not_called()
        self.assertEqual(len(db.find_capabilities("-","reviewed")),len(learn.SKILLS))

    def test_distinct_hosts_and_dedup(self):
        self.block("contract","dev")
        self.tick()
        self.assertEqual(self.db.learning_snapshot()["actions"][GAP],"observe")
        self.block("fl")
        self.tick()
        self.assertFalse(self.tick())
        self.tick(1)
        self.assertEqual(len(self.db.list_capability_proposals()),1)
        self.assertNotIn("private",str(self.db.learning_snapshot()))
        self.assertNotIn("private",learn.access(self.db,self.s,42))
        self.assertIn("отказ",learn.access(self.db,self.s,42))
        self.assertIn("очереди",learn.priority(self.db))

    def test_reuse_and_permissions(self):
        self.db.register_capability("crm-csv","CRM","disabled tool","2","disabled")
        self.db.register_capability(GAP,"API","approved tool","3","active")
        self.block("fl","wl")
        self.tick()
        self.assertEqual(self.db.learning_snapshot()["actions"][GAP],"reuse")
        self.assertEqual(self.db.find_capabilities("CRM")[0]["status"],"disabled")
        self.assertFalse(self.db.list_capability_proposals())

    def test_knowledge_and_challenge(self):
        self.db.record_knowledge("market-verification","session","engineering","test")
        self.block("fl","wl",reason="challenge")
        self.tick()
        self.assertIn("knowledge",self.db.learning_snapshot()["actions"].values())
        self.assertIn("запросил проверку",learn.access(self.db,self.s,42))
        self.assertFalse(self.db.list_capability_proposals())

    def test_failure_recovery_and_history(self):
        real = learn.exercise
        def flaky(key,seed):
            if key=="invoice-check":
                raise ValueError("private customer text")
            return real(key,seed)
        with patch.object(learn,"exercise",flaky):
            self.tick()
            self.assertFalse(self.db.list_capability_proposals())
            self.tick(1)
            self.assertEqual(len(self.db.list_capability_proposals()),1)
            self.assertIn("сбой",learn.priority(self.db))
            self.assertNotIn("private",str(self.db.learning_snapshot()))
        self.tick(2)
        self.assertIn("снова проходит",learn.report(self.db,self.s,42))
        for day in range(3,33):
            self.tick(day)
        self.assertEqual(len(self.db.learning_snapshot()["history"]),29)

    def test_pause_and_owner(self):
        self.db.set_paused(True)
        self.assertFalse(self.tick())
        self.assertFalse(self.db.learning_snapshot())
        for handler in (learn.report,learn.access):
            with self.assertRaises(PermissionError):
                handler(self.db,self.s,43)

    def test_shortcuts(self):
        self.tick()
        bot = TelegramBot(self.s,self.db)
        def send(text,user=42,**extra):
            bot.send = Mock()
            bot._handle({"message":dict(text=text,message_id=2,chat=dict(type="private",id=user),
                                        **{"from":{"id":user}},**extra)})
            return bot.send.call_args.args[1] if bot.send.called else ""
        for text,label in [("Чему ты научился?","Самопроверка"),("/access","Доступ к источникам")]:
            self.assertIn(label,send(text))
            self.assertNotIn(label,send(text,forward_origin={}))
            self.assertNotIn(label,send(text,43))
        self.assertIsNone(self.db.next_job())
