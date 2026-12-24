"""Production-like restart tests with no live network, user messages or tokens."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from skynet_runtime import offer_rules as rules, self_build as worker
from skynet_runtime.store import Store


class BuildCycle(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "data.db"
        self.store = Store(self.path)
        self.addCleanup(lambda: self.store.close())
        self.settings = SimpleNamespace(telegram_ready=True, telegram_allowed_user_ids={77})
        self.calls = []
        for context in (patch.dict(os.environ, SKYNET_SELF_BUILD="v1", RAILWAY_GIT_BRANCH="main",
                                   SKYNET_GITHUB_TOKEN="placeholder", RAILWAY_GIT_COMMIT_SHA="a"*40),
                        patch("skynet_runtime.owner_plan.director_ready", return_value=True),
                        patch.object(worker.build_models,"call",side_effect=self.answer)):
            context.start()
            self.addCleanup(context.stop)

    def answer(self, store, role, packet, guard):
        self.assertTrue(guard())
        self.calls.append(role)
        topic = next(k for k in worker.TOPICS if packet['spec']==rules.specification(k))
        if role=="design":
            return "done",dict(focus="coverage")
        if role=="build":
            return "done",dict(rules=rules.synthesize(topic))
        winner, = [x for x in ("a","b") if rules.evaluate(topic,packet[x]) == 16]
        mask = next(i for i in range(16) if rules.dispatch(topic,packet["a"],i)!=rules.dispatch(topic,packet["b"],i))
        return "done",dict(choice=winner,witness=mask)

    def run_once(self):
        worker.cycle(self.store, self.settings)

    def restart(self):
        self.store.close()
        self.store=Store(self.path)

    def test_finishes_two_different_programs_once_and_reuses_on_restart(self):
        self.assertIsNone(worker.active_program(self.store,"CRM"))
        self.run_once()
        self.restart()
        self.run_once()
        self.assertEqual(self.calls,["design","build","review"]*2)
        for topic in worker.TOPICS:
            self.assertEqual(rules.evaluate(topic,worker.active_program(self.store,topic)),16)
        self.store.set_paused(True)
        self.assertIsNone(worker.active_program(self.store,"CRM"))

    def test_disagreement_or_weak_witness_never_activates(self):
        def bad(*args):
            if args[1]=="review":
                return "done",dict(choice="neither",witness=0)
            return self.answer(*args)
        worker.build_models.call.side_effect=bad
        self.run_once()
        self.assertIsNone(worker.active_program(self.store,"CRM"))

    def test_no_send_after_uncertain_restart(self):
        worker.build_models.call.side_effect=TimeoutError
        self.run_once()
        n=worker.build_models.call.call_count
        self.assertGreater(n,0)
        self.restart()
        self.run_once()
        self.assertEqual(worker.build_models.call.call_count,n)
        self.assertIsNone(worker.active_program(self.store,"CRM"))

    def test_pause_disable_and_stale_main_block_all_new_work(self):
        for key,value in [("SKYNET_SELF_BUILD",""),("RAILWAY_GIT_BRANCH","dev"),("RAILWAY_GIT_COMMIT_SHA","")]:
            with patch.dict(os.environ,{key:value}):
                self.run_once()
        with patch("skynet_runtime.owner_plan.director_ready",return_value=False):
            self.run_once()
        self.store.set_paused(True)
        self.run_once()
        self.assertEqual(self.calls,[])

    def test_red_rule_is_corrected_before_blind_comparison(self):
        def bad(*args):
            if args[1]=="build":
                return "done",dict(rules=[[1,0,"duplicate"]])
            return self.answer(*args)
        worker.build_models.call.side_effect=bad
        self.run_once()
        self.assertEqual(rules.evaluate("CRM",worker.active_program(self.store,"CRM")),16)

    def test_correct_vote_but_false_example_cannot_pass(self):
        def bad(*args):
            code, result = self.answer(*args)
            if args[1]=="review":
                result["witness"]=0
            return code, result
        worker.build_models.call.side_effect=bad
        self.run_once()
        self.run_once()
        self.assertEqual(self.calls.count("review"),2)
        self.assertIsNone(worker.active_program(self.store,"CRM"))

    def test_paused_during_response_never_activates_or_buys_another_reply(self):
        def pause(*args):
            outcome=self.answer(*args)
            if args[1]=="review":
                self.store.set_paused(True)
            return outcome
        worker.build_models.call.side_effect=pause
        self.run_once()
        self.assertEqual(self.calls,["design","build","review"])
        self.assertIsNone(worker.active_program(self.store,"CRM"))
        self.store.set_paused(False)
        worker.build_models.call.side_effect=self.answer
        self.run_once()
        self.assertEqual(self.calls,["design","build","review"]*2)
        self.assertIsNotNone(worker.active_program(self.store,"CRM"))

    def test_one_topic_fault_isolated_and_active_proof_rechecked(self):
        def fail(*args):
            if args[2]["spec"]==rules.specification("CRM"):
                raise ConnectionError
            return self.answer(*args)
        worker.build_models.call.side_effect=fail
        self.run_once()
        self.assertIsNone(worker.active_program(self.store,"CRM"))
        topic="Таблицы"
        self.assertIsNotNone(worker.active_program(self.store,topic))
        key=worker._key(topic)
        rec=worker._read(self.store,key)
        self.assertTrue(worker._save(self.store,key,rec,dict(rec,owner=66)))
        self.assertIsNone(worker.active_program(self.store,topic))

    def test_audit_counts_only_current_drafts_without_leaking_payload(self):
        from datetime import datetime,timezone
        from skynet_runtime import sales
        row=dict(topics=["CRM"],probe=["duplicate","email"],url="private-url.test")
        snap=dict(day=datetime.now(timezone.utc).date().isoformat(),version=sales.VERSION,
                  offers=[dict(signature=sales.signature("1",row))],samples={})
        with patch.object(self.store,"sales_snapshot",return_value=snap), \
                patch.object(sales,"candidates",return_value=[("1", row), ("2", row)]), \
                self.assertLogs("skynet",level="INFO") as captured:
            self.run_once()
            self.run_once()
        messages=[m for m in captured.output if "SelfBuildAudit" in m]
        self.assertEqual(len(messages),1)
        self.assertIn("live_drafts=1 matching=1", messages[0])
        self.assertNotIn(row["url"], str(captured.output))

    def test_primary_denied_falls_back_to_independent_flash_once(self):
        order=[]
        def service(*args):
            order.append(args[1])
            if args[1]=="design":
                return "auth",None
            self.assertEqual(args[1],"flash_review")
            return self.answer(*args)
        worker.build_models.call.side_effect=service
        self.run_once()
        self.restart()
        self.run_once()
        self.assertEqual(order,["design","flash_review","flash_review"])
        for topic in worker.TOPICS:
            row=worker._read(self.store,worker._key(topic))
            self.assertEqual((row["author"],row["reviewer"]),("local","flash"))
            self.assertEqual(rules.evaluate(topic,worker.active_program(self.store,topic)),16)

    def test_no_switch_after_unresolved_outcome_or_real_disagreement(self):
        def service(*args):
            if args[1]=="design":
                return "auth",None
            return "done",dict(choice="neither",witness=0)
        worker.build_models.call.side_effect=service
        self.run_once()
        self.run_once()
        self.assertEqual(worker.build_models.call.call_count,3)
        self.assertIsNone(worker.active_program(self.store,"CRM"))

    def test_no_second_paid_opinion_after_review_permission_failure(self):
        def service(*args):
            if args[1]=="review":
                return "auth",None
            return self.answer(*args)
        worker.build_models.call.side_effect=service
        self.run_once()
        self.assertIsNone(worker.active_program(self.store,"CRM"))
        self.assertEqual(self.calls.count("build"),1)

    def test_local_compiler_formal_fallback_is_labelled_and_rechecks_all_cases(self):
        worker.build_models.call.return_value=("off",None)
        worker.build_models.call.side_effect=None
        self.run_once()
        for topic in worker.TOPICS:
            row=worker._read(self.store,worker._key(topic))
            self.assertEqual((row["author"],row["reviewer"]),("local","matrix"))
            p=worker.active_program(self.store,topic)
            for mask,label in rules.cases(topic):
                self.assertEqual(rules.dispatch(topic,p,mask),label)

    def test_audit_after_cold_start_new_draft_and_expiry_in_same_window(self):
        from datetime import datetime, timezone
        from skynet_runtime import sales
        row = dict(topics=["CRM"],probe=["email"],url="example.test")
        live = dict(day=datetime.now(timezone.utc).date().isoformat(),version=sales.VERSION,
                    offers=[dict(signature=sales.signature("1",row))],samples={})
        with patch.object(self.store,"sales_snapshot",side_effect=[{},live,live,live]), \
                patch.object(sales,"candidates",side_effect=[[("1",row)],[("1",row)],[]]), \
                self.assertLogs("skynet",level="INFO") as capture:
            for _ in range(4):
                self.run_once()
        reports = [m.split("live_drafts=")[1] for m in capture.output if "SelfBuildAudit" in m]
        self.assertEqual(reports, ["0 matching=0","1 matching=1","0 matching=0"])
        self.assertEqual(self.calls, ["design","build","review"] * 2)

    def test_samples_persist_without_personal_data_and_expand_once(self):
        self.run_once()
        topic="CRM"
        program=worker.active_program(self.store,topic)
        key=worker._key(topic)+":samples"
        first=worker._read(self.store,key)
        self.assertEqual(set(first["tests"]),{"3"})
        self.restart()
        self.run_once()
        self.assertEqual(worker._read(self.store,key),first)
        worker._expand(self.store,topic,program,{15},first["window"],77)
        second=worker._read(self.store,key)
        self.assertEqual(set(second["tests"]),{"3","15"})
        for w in range(1,16):
            worker._expand(self.store,topic,program,set(),first["window"]+w,77)
        last=worker._read(self.store,key)
        self.assertEqual(len(last["tests"]),8)
        self.assertEqual(set(last),{"tests","window"})
        self.assertNotIn("@",str(last))
        self.assertEqual(len(self.calls),6)

    def test_failed_real_parser_check_never_activates(self):
        with patch("skynet_runtime.work_probe.verify",side_effect=RuntimeError):
            self.run_once()
        self.assertIsNone(worker.active_program(self.store,"CRM"))
        self.run_once()
        self.assertIsNotNone(worker.active_program(self.store,"CRM"))
        self.assertEqual(len(self.calls),6)
