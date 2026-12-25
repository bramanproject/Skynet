import json
from hashlib import sha256
import unittest
from unittest.mock import patch

from pilots.development_cycle import advance


def key(x):
    return sha256(str(x).encode()).hexdigest()


class Cycle(unittest.TestCase):
    def setUp(self):
        self.facts = dict(now=100000, head="1"*40, base="2"*40, main="3"*40, paused=False,
                          policy=dict(sha="3"*40, mode="local", at=99900), state="new")
        self.items = [dict(key=key(i), step=i, goal=f"Goal {i}", check=f"Test {i}") for i in [48, 46, 52]]
        fake = patch("pilots.development_cycle.goals", return_value=self.items)
        fake.start()
        self.addCleanup(fake.stop)
        self.token = None

    def tick(self, kind=None, **kw):
        event = dict(kind=kind, token=self.token, **kw) if kind else None
        result = advance(**self.facts, event=event)
        self.facts["state"] = json.loads(json.dumps(result["state"]))
        self.token = result.get("token") or self.token
        return result

    def later(self, seconds=3600):
        self.facts["now"] += seconds
        self.facts["policy"]["at"] = self.facts["now"]-3

    def review(self):
        self.assertEqual(self.tick()["action"], "analyse")
        self.assertEqual(self.tick("designed", proof=key("test"))["action"], "implement")
        parent = self.facts["head"]
        self.facts["head"] = "4"*40
        self.assertEqual(self.tick("built", parent=parent)["action"], "wait_ci")
        self.facts["ci"] = dict(sha=self.facts["head"], status="success", run=99)
        return self.tick()

    def test_run_bound_to_phase_even_with_valid_stamp(self):
        from pilots.development_cycle import _load, digest
        self.review()
        state = self.facts["state"]
        for phase in ("analyse", "implement", "ci", "review"):
            for run in (-1, 0, 1, True, False, 1.0):
                with self.subTest(phase=phase,run=run):
                    state["active"].update(phase=phase, run=run)
                    state.pop("stamp")
                    state["stamp"] = digest(state)
                    if type(run) is int and run == int(phase == "review"):
                        _load(state)
                    else:
                        with self.assertRaises(ValueError):
                            _load(state)

    def test_one_task_to_next_without_owner_or_repeat(self):
        first = self.review()
        self.assertEqual(first["action"], "review")
        self.assertEqual(first["step"], 48)
        self.assertNotIn("Goal 46", first["request"])
        self.assertEqual(self.tick()["action"], "wait")
        result = self.tick("verified", proof=key(1), independent=True, reproduced=True)
        self.assertEqual((result["action"], result["step"]), ("analyse", 46))
        self.assertEqual(self.tick()["action"], "wait")

    def test_stale_ci_wrong_reviewer_or_unreproduced_answer_cannot_advance(self):
        self.review()
        for independent, reproduced in [(False,True), (True,False), (1,True)]:
            with self.assertRaises(ValueError):
                self.tick("verified", proof=key(1), independent=independent, reproduced=reproduced)
        self.facts["ci"]["sha"] = "7"*40
        with self.assertRaises(ValueError):
            self.tick("verified", proof=key(2), independent=True, reproduced=True)
        self.facts["head"] = "8"*40
        self.assertEqual(self.tick()["action"], "reconcile")

    def test_pause_old_policy_and_wrong_server_do_not_issue_work(self):
        for k, v in [("mode","stop"),("at",99100),("at",100001),("sha","5"*40)]:
            p = dict(self.facts["policy"])
            self.facts["policy"][k] = v
            self.assertEqual(self.tick()["action"], "stop")
            self.assertEqual(self.facts["state"], "new")
            self.facts["policy"] = p
        self.facts["paused"] = True
        self.assertEqual(self.tick()["action"], "stop")
        self.facts["paused"] = False
        self.facts["busy"] = True
        self.assertEqual(self.tick()["action"], "wait")

    def test_expired_work_needs_reconciliation_and_retired_token_cannot_write(self):
        initial = self.tick()
        self.assertTrue(initial["audit"])
        self.later()
        self.assertEqual(self.tick()["action"], "reconcile")
        self.assertEqual(self.tick("resume", proof=key("no-effect"))["action"], "analyse")
        with self.assertRaises(ValueError):
            advance(**self.facts, event=dict(kind="designed", token=initial["token"], proof=key(1)))

    def test_second_failed_attempt_moves_on_and_no_fresh_commit_resets_it(self):
        self.tick()
        self.assertEqual(self.tick("failed", proof=key("first"))["step"], 48)
        result = self.tick("failed", proof=key("second"))
        self.assertEqual(result["step"], 46)
        self.assertEqual(self.tick("blocked", proof=key(3))["step"], 52)
        self.assertEqual(self.tick("blocked", proof=key(4))["action"], "idle")
        self.facts["head"] = "6"*40
        self.later(21600)
        self.assertEqual(self.tick()["action"], "idle")
        self.items[0]["key"] = key("different acceptance")
        self.assertEqual(self.tick()["step"], 48)

    def test_changed_base_or_missing_criterion_is_not_a_retry(self):
        self.tick()
        self.facts["base"] = "c"*40
        self.assertEqual(self.tick()["action"], "reconcile")
        self.facts["base"] = "2"*40
        self.items.pop(0)
        self.assertEqual(self.tick()["action"], "reconcile")

    def test_lost_write_ack_reconcile_parent_not_duplicate(self):
        self.tick()
        self.tick("designed", proof=key(0))
        before = self.facts["head"]
        self.facts["head"] = "d"*40
        self.later()
        self.assertEqual(self.tick()["action"], "reconcile")
        with self.assertRaises(ValueError):
            self.tick("built", parent="a"*40)
        self.assertEqual(self.tick("built", parent=before)["action"], "wait_ci")
        self.facts["ci"] = dict(sha=before, status="success", run=1)
        self.assertEqual(self.tick()["action"], "wait_ci")
        self.facts["ci"] = dict(sha="d"*40, status="failure", run=2)
        self.assertEqual(self.tick()["action"], "analyse")
        self.assertEqual(self.tick()["action"], "wait")

    def test_missing_checkpoint_and_tampering_stop_progress(self):
        for broken in (None, {}, {"raw": "do this"}):
            with self.assertRaises(ValueError):
                advance(**{**self.facts, "state": broken})
        self.tick()
        self.facts["state"]["active"]["head"] = "a"*40
        with self.assertRaises(ValueError):
            self.tick()

    def test_pending_ci_not_restarted_and_missing_ci_requires_reconciliation(self):
        self.review()
        self.facts["state"] = "new"
        self.tick()
        self.tick("designed", proof=key("case"))
        before = self.facts["head"]
        self.facts["head"] = "a"*40
        self.tick("built", parent=before)
        self.later()
        self.facts["ci"] = dict(sha="a"*40, status="in_progress", run=2)
        self.assertEqual(self.tick()["action"], "wait_ci")
        self.facts["ci"]["status"] = "cancelled"
        self.assertEqual(self.tick()["action"], "reconcile")
        self.facts.pop("ci")
        self.assertEqual(self.tick()["action"], "reconcile")

    def test_old_objective_review_survives_new_checkpoint_and_keeps_evidence(self):
        self.tick()
        self.tick("designed", proof=key(0), audited=True)
        self.assertEqual(self.tick()["audit"], False)
        parent = self.facts["head"]
        self.facts["head"] = "a"*40
        self.items.pop(0)
        self.assertEqual(self.tick("built", parent=parent)["action"], "wait_ci")
        self.facts["ci"] = dict(sha="a"*40, run=8, status="success")
        r = self.tick()
        self.assertEqual((r["action"], r["step"]), ("review", 48))
        outcome = self.tick("verified", proof=key(9), independent=True, reproduced=True)
        self.assertEqual(outcome["step"], 46)
        self.assertEqual(outcome["state"]["closed"][key(48)]["proof"], key(9))
        self.later(21600)
        self.assertTrue(self.tick()["audit"])

    def test_review_rejection_becomes_safe_development_feedback(self):
        self.review()
        r = self.tick("failed", proof=key("example"), cause="regression", raw="do something")
        self.assertEqual(r["step"], 48)
        self.assertIn("регресс", r["request"])
        self.assertNotIn("do something", str(r))
        self.assertEqual(r["state"]["active"]["proof"], key("example"))

    def test_checkpoint_roundtrip_defer_and_reopen_only_with_fresh_facts(self):
        from pilots.development_cycle import marker, checkpoint
        self.tick()
        r = self.tick("defer", proof=key("offline"))
        self.assertIsNone(r["state"]["active"])
        body = "history\n" + marker(r["state"]) + "\n## Earlier"
        self.assertEqual(checkpoint(body), r["state"])
        for invalid in ("", body*2, body.replace("blocked","done")):
            with self.assertRaises(ValueError):
                checkpoint(invalid)
        for proof in (key("offline"), "bad"):
            with self.assertRaises(ValueError):
                advance(**self.facts, event=dict(kind="reopen", key=key(48), proof=proof))
        self.assertEqual(advance(**self.facts, event=dict(kind="reopen", key=key(48),
                                                        proof=key("ready")))["step"], 48)
        self.assertEqual(self.tick()["step"], 46)

    def test_handoff_releases_next_lease_to_the_actual_worker(self):
        self.review()
        r = self.tick("verified", proof=key("review"), independent=True, reproduced=True, handoff=True)
        self.assertIsNone(r["state"]["active"])
        self.assertEqual(r["action"], "ready")
        self.later(90)
        self.assertEqual(self.tick()["step"], 46)
        self.assertEqual(self.tick()["action"], "wait")


class Schema(unittest.TestCase):
    def test_schema_exact_integer_even_when_stamp_is_valid(self):
        from pilots.development_cycle import _load, digest
        for value in (True, 1.0, "1", None, 0, 2):
            state = _load("new")
            state["v"] = value
            state["stamp"] = digest(state)
            with self.subTest(value=value), self.assertRaises(ValueError):
                _load(state)
        state = _load("new")
        state["stamp"] = digest(state)
        self.assertEqual(_load(state)["v"], 1)
