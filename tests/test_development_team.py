"""Check cross-role handoff through real controller state. No external provider."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock

from pilots.development_cycle import advance, digest
from pilots.development_team import review_change


class Team(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "review.sqlite"
        self.facts = dict(now=9000, head="a"*40, base="b"*40, main="c"*40, paused=False,
                          policy=dict(at=8998, sha="c"*40, mode="local"), state="new")
        for kind in ("analyse", "implement", "ci", "review"):
            if kind == "analyse":
                r = advance(**self.facts)
            elif kind == "implement":
                r = advance(**self.facts, event=dict(token=r["token"], kind="designed",
                                                     proof=digest("case"), audited=True))
            elif kind == "ci":
                self.facts["head"] = "e"*40
                r = advance(**self.facts, event=dict(token=r["token"], kind="built", parent="a"*40))
            else:
                self.facts["ci"] = dict(status="success", run=10, sha="e"*40)
                r = advance(**self.facts)
            self.facts["state"] = r["state"]
        self.assertEqual(r["action"], "review")
        self.step = r["step"]
        self.args = dict(observe=lambda: self.facts, token=r["token"], author="engineer",
                         reviewer="critic", candidate="seven", control="one", criterion="Five characters",
                         send=Mock(side_effect=self.critic), reproduce=Mock(return_value=(True,False)))

    def critic(self, packet):
        self.assertEqual(set(packet), {"criterion","id","artifacts"})
        return "critic", dict(id=packet["id"], results={
            label:dict(verdict="pass" if len(text)==5 else "fail", reason="Count the letters",
                       example="Read the string " + text)
            for label,text in packet["artifacts"].items()})

    def run_step(self):
        with closing(sqlite3.connect(self.db)) as db:
            return review_change(db, **self.args)

    def test_pass_reproduced_bad_control_advances_once(self):
        r = self.run_step()
        self.assertEqual(r["action"], "analyse")
        self.assertNotEqual(r["step"], self.step)
        self.assertNotIn("seven", str(r))
        self.assertEqual(self.run_step(), r)
        self.args["send"].assert_called_once()

    def test_reviewer_cannot_be_the_author(self):
        self.args["reviewer"] = "ENGINEER"
        with self.assertRaises(ValueError):
            self.run_step()
        self.args["send"].assert_not_called()

    def test_detected_defect_returns_to_analyst(self):
        self.args.update(candidate="four", control="three", reproduce=Mock(return_value=(False, True)))
        r = self.run_step()
        job = r["state"]["active"]
        self.assertEqual((r["action"], r["step"], job["attempt"], job["cause"]),
                         ("analyse", self.step, 2, "regression"))
        self.assertFalse(r["state"]["closed"])
        self.args["reproduce"].assert_called_once_with()

    def test_timeout_restart_then_lookup(self):
        self.args["send"].side_effect = TimeoutError
        pending = self.run_step()
        self.assertEqual(pending["action"], "pending")
        self.assertEqual(pending, self.run_step())
        self.args["reproduce"].assert_not_called()
        packet = self.args["send"].call_args.args[0]
        self.args["lookup"] = Mock(return_value=self.critic(packet))
        self.assertNotEqual(self.run_step()["step"], self.step)
        self.args["lookup"].assert_called_once_with(pending["id"])
        self.args["send"].assert_called_once()

    def test_cancel_stays_cancelled_after_restart(self):
        self.args["send"].side_effect = TimeoutError
        pending = self.run_step()
        self.args.update(cancelled=True, lookup=Mock())
        self.assertEqual(self.run_step()["action"], "cancelled")
        self.args["cancelled"] = False
        result = self.run_step()
        self.assertEqual((result["action"], result["id"]), ("cancelled", pending["id"]))
        self.assertEqual(result["state"], self.facts["state"])
        self.args["send"].assert_called_once()
        self.args["lookup"].assert_not_called()
        self.args["reproduce"].assert_not_called()

    def test_require_exact_reproduction(self):
        for observation in (True, (1, 0), [True, False], (True,), (True, False, False), (False, True)):
            with self.subTest(observation=observation), self.assertRaises(ValueError):
                self.args["reproduce"].return_value = observation
                self.run_step()
        self.args["send"].assert_called_once()

    def test_control_must_expose_error(self):
        self.args.update(control="three", reproduce=lambda: (True, True))
        with self.assertRaises(ValueError):
            self.run_step()

    def test_changed_ci_during_review(self):
        def send(packet):
            self.facts["ci"]["run"] += 1
            return self.critic(packet)

        self.args["send"].side_effect = send
        with self.assertRaises(ValueError):
            self.run_step()
        self.args["reproduce"].assert_not_called()

    def test_policy_replaced_in_place_during_reproduction(self):
        def reproduce():
            self.facts["policy"]["permissions"] = "changed"
            return True, False

        self.args["reproduce"].side_effect = reproduce
        with self.assertRaises(ValueError):
            self.run_step()

    def test_expired_lease_before_send(self):
        self.facts["now"] = self.facts["state"]["active"]["until"]
        self.facts["policy"]["at"] = self.facts["now"]
        with self.assertRaises(ValueError):
            self.run_step()
        self.args["send"].assert_not_called()

    def test_fresh_policy_for_same_main(self):
        def observe():
            self.facts["now"] += 1
            self.facts["policy"]["at"] = self.facts["now"]
            return self.facts

        self.args["observe"] = observe
        self.assertNotEqual(self.run_step()["step"], self.step)
        self.args["send"].assert_called_once()

    def test_expired_ticket_uses_lookup_only_and_survives_worker_handoff(self):
        self.args["send"].side_effect = TimeoutError
        pending = self.run_step()
        packet = self.args["send"].call_args.args[0]
        self.facts["now"] += 3600
        self.facts["policy"]["at"] = self.facts["now"]
        self.args.update(lookup=Mock(return_value=self.critic(packet)), recover=pending["id"], handoff=True)
        r = self.run_step()
        self.assertEqual(r["action"], "ready")
        self.assertIsNone(r["state"]["active"])
        self.args["lookup"].assert_called_once_with(pending["id"])
        self.args["send"].assert_called_once()
        self.args["control"] = "changed"
        with self.assertRaises(ValueError):
            self.run_step()
        self.args["send"].assert_called_once()

    def test_disagreement_does_not_accept_reproduced_candidate_alone(self):
        self.args.update(candidate="four", control="one", reproduce=lambda: (True, False))
        with self.assertRaises(ValueError):
            self.run_step()
        self.args["send"].assert_called_once()
