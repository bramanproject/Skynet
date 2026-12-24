"""No live models. Exercise the handoff between agenda, Astra and the local checks."""
import os
import tempfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from skynet_runtime import autonomy, owner_plan, portfolio, self_build
from skynet_runtime.store import Store


class DirectedPortfolio(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.store = Store(directory + "/state.db")
        self.addCleanup(self.store.close)
        self.sha = "a"*40
        self.enterContext(patch.dict(os.environ, RAILWAY_GIT_BRANCH="main", SKYNET_SELF_BUILD="v1",
                                     SKYNET_GITHUB_TOKEN="fixture", RAILWAY_GIT_COMMIT_SHA=self.sha))
        self.now = datetime(2026, 12, 24, tzinfo=timezone.utc)
        self.enterContext(patch.object(portfolio, "clock", side_effect=lambda: self.now))
        self.task = dict(id="local", source="chat", priority="direct", title="private",
                         status="doing", local_checks=["delivery", "cadence", "dispatch", "shell"])
        blocked = dict(self.task, id="other", after="missing", local_checks=["prospects"])
        self.plan = owner_plan._Plan(dict(tasks=[self.task, blocked], priorities={"desk":"long"}), "", False)
        self.plan.revision = self.sha
        self.enterContext(patch.object(owner_plan, "_remote", self.plan))
        self.enterContext(patch.object(owner_plan, "director_ready", return_value=True))
        self.issue = self_build.direct
        self.direct = self.enterContext(patch.object(self_build, "direct"))
        self.work = self.enterContext(patch.object(portfolio, "work", wraps=portfolio.work))

    def cycle(self):
        def guard():
            return bool(autonomy.active(self.store, 1, self.sha) and owner_plan.current() is self.plan)
        return portfolio.cycle(self.store, SimpleNamespace(), 1, self.sha, self.plan, guard)

    def proof(self, kind):
        return autonomy.read(self.store, portfolio.KEY + kind)

    def test_one_selected_check_per_tick_and_no_paid_replay(self):
        self.direct.side_effect = ["delivery", "cadence"]
        first = self.cycle()
        self.assertEqual(self.direct.call_args.args[4], ["cadence", "delivery"])
        self.assertEqual(len(self.direct.call_args.args[5]), 2)
        self.assertEqual(self.direct.call_args.args[5][1], self.proof("delivery")["stamp"])
        self.assertEqual(first["cadence"], "waiting")
        self.assertEqual(first["delivery"], self.proof("delivery")["stamp"])
        self.assertEqual(self.work.call_count, 1)
        second = self.cycle()
        self.assertEqual(self.direct.call_args.args[4], ["cadence"])
        self.assertEqual(self.cycle(), second)
        self.assertEqual([c.args[0] for c in self.work.call_args_list], ["delivery", "cadence"])
        self.assertEqual(self.direct.call_count, 2)

    def test_hold_failure_unknown_and_ineligible_operations_wait(self):
        for answer in [None, "hold", "shell", {"command":"delivery"}, "dispatch", "prospects", TimeoutError()]:
            self.direct.side_effect = [answer]
            self.assertEqual(self.cycle()["delivery"], "waiting")
        self.work.assert_not_called()
        self.assertFalse(self.proof("delivery"))

    def test_transport_gets_only_ids_and_reuses_order_after_local_failure(self):
        self.direct.side_effect = self.issue
        self.work.side_effect = [ValueError(), dict(checks=8, decision="synthetic")]
        with patch.object(self_build.build_models, "call", return_value=("done", {"command":"delivery"})) as call:
            self.cycle()
            self.assertFalse(self.proof("delivery"))
            self.cycle()
        self.assertEqual(call.call_count, 1)
        self.assertEqual(call.call_args.args[1:3], ("dispatch", {"options":["cadence", "delivery"]}))
        self.assertEqual(self.proof("delivery")["checks"], 8)

    def test_changed_day_or_task_during_decision_discards_command(self):
        def change(*args):
            self.now += timedelta(days=1)
            return "delivery"
        self.direct.side_effect = change
        self.cycle()
        def cancel(*args):
            self.task["status"] = "blocked"
            return "delivery"
        self.direct.side_effect = cancel
        self.cycle()
        self.work.assert_not_called()
        self.assertFalse(self.proof("delivery"))

    def test_changed_sha_and_pause_during_decision_block_work(self):
        def change(*args):
            os.environ["RAILWAY_GIT_COMMIT_SHA"] = "b"*40
            return "delivery"
        self.direct.side_effect = change
        self.cycle()
        os.environ["RAILWAY_GIT_COMMIT_SHA"] = self.sha
        def pause(*args):
            self.store.set_paused(True)
            return "delivery"
        self.direct.side_effect = pause
        self.cycle()
        self.assertEqual(self.direct.call_count, 2)
        self.work.assert_not_called()

    def test_changed_input_or_task_during_work_invalidates_proof(self):
        self.direct.return_value = "delivery"
        def change(*args):
            self.now += timedelta(days=1)
            return dict(checks=1, decision="synthetic")
        self.work.side_effect = change
        self.cycle()
        self.assertFalse(self.proof("delivery"))
        def modify(*args):
            self.task["check"] = "updated"
            return dict(checks=1, decision="synthetic")
        self.work.side_effect = modify
        self.cycle()
        self.assertEqual(self.work.call_count, 2)
        self.assertFalse(self.proof("delivery"))
