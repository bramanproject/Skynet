"""Local acceptance tests for replaying a successful route on fresh inputs."""
import json
import unittest

from pilots.success_path import learn, replay


DATA = [("inspect", "schema"), ("transform", "converted"), ("verify", "balanced")]
DEV = [("reproduce", "red"), ("build", "changed"), ("verify", "green"),
       ("review", "independent")]


def events(route):
    return [(step, check, True) for step, check in route]


class SuccessPath(unittest.TestCase):
    def test_transfer_uses_new_inputs_and_keeps_only_step_and_check_names(self):
        def job(rows, expected):
            converted = []

            def perform(step):
                if step == "inspect":
                    return tuple(rows)
                if step == "transform":
                    converted.extend(int(row["qty"]) for row in rows)
                    return converted
                return sum(converted)

            def verify(check, value):
                if check == "schema":
                    return all(row["qty"].isdigit() for row in value)
                if check == "converted":
                    return value == expected
                return check == "balanced" and value == sum(expected)

            return perform, verify, converted

        perform, verify, _ = job([{"qty": "17", "note": "private source"}], [17])
        recipe = learn([(s, c, verify(c, perform(s))) for s, c in DATA])
        self.assertEqual(recipe, json.dumps(DATA, separators=(",", ":")))
        perform, verify, output = job([{"qty": "03"}, {"qty": "5"}], [3, 5])
        self.assertEqual(replay(recipe, allowed=lambda s: True,
                                perform=perform, verify=verify), 3)
        self.assertEqual(output, [3, 5])

    def test_guard_each_action_and_check_including_independent_review(self):
        calls = []

        def allowed(step):
            calls.append(("allow", step))
            return True

        def perform(step):
            calls.append(("run", step))
            return step

        def verify(check, result):
            calls.append(("check", check, result))
            return True

        self.assertEqual(replay(learn(events(DEV)), allowed=allowed,
                                perform=perform, verify=verify), 4)
        expected = []
        for step, check in DEV:
            expected.extend([("allow", step), ("run", step),
                             ("allow", step), ("check", check, step)])
        self.assertEqual(calls, expected)

    def test_resume_after_interruption_reads_back_without_repeating_writes(self):
        recipe = learn(events(DATA))
        writes, checks = [], []

        def perform(step):
            writes.append(step)
            return step

        def verify(check, result):
            checks.append((check, result))
            step = dict((c, s) for s, c in DATA)[check]
            return step in writes if result is None else result == step

        with self.assertRaises(PermissionError):
            replay(recipe, allowed=lambda step: step != "verify",
                   perform=perform, verify=verify)
        self.assertEqual(writes, ["inspect", "transform"])
        checks.clear()
        self.assertEqual(replay(recipe, start=2, allowed=lambda s: True,
                                perform=perform, verify=verify), 3)
        self.assertEqual(checks, [("schema", None), ("converted", None),
                                  ("balanced", "verify")])
        self.assertEqual(writes, ["inspect", "transform", "verify"])

    def test_failed_readback_even_at_end_blocks_completion(self):
        for start in (1, 2, 3):
            with self.subTest(start=start), self.assertRaises(RuntimeError):
                replay(learn(events(DATA)), start=start, allowed=lambda s: True,
                       perform=self.fail, verify=lambda c, v: False)

    def test_revocation_blocks_check_after_action_or_before_readback(self):
        for start in (0, 1):
            actions = []

            def perform(step):
                actions.append(step)
                return step

            def forbidden(*args):
                self.fail("verification after revocation")

            with self.subTest(start=start), self.assertRaises(PermissionError):
                replay(learn(events(DATA)), start=start,
                       allowed=lambda s: start == 0 and not actions,
                       perform=perform, verify=forbidden)
            self.assertEqual(actions, [] if start else ["inspect"])

    def test_failed_verification_stops_before_next_effect(self):
        actions, checks = [], []

        def perform(step):
            actions.append(step)
            return step

        def reject(check, result):
            checks.append((check, result))
            return False

        with self.assertRaises(RuntimeError):
            replay(learn(events(DATA)), allowed=lambda s: True,
                   perform=perform, verify=reject)
        self.assertEqual(checks, [("schema", "inspect")])
        self.assertEqual(actions, ["inspect"])

    def test_reject_incomplete_reordered_and_untrusted_routes_before_callbacks(self):
        for route in ([], DATA[:-1], DEV[:-1], DATA[::-1], DATA + DATA,
                      [DATA[0], DATA[0], DATA[2]], DEV[:2] + DATA[2:],
                      DATA[:2] + [("verify", "green")],
                      DATA[:2] + [("private source", "balanced")],
                      DEV[:3] + [("review", "token=private")]):
            with self.subTest(route=route):
                with self.assertRaises(ValueError):
                    learn(events(route))
                with self.assertRaises(ValueError):
                    replay(json.dumps(route, separators=(",", ":")),
                           allowed=self.fail, perform=self.fail, verify=self.fail)

    def test_learn_requires_exact_success_tuples(self):
        for event in (("inspect", "schema", False), ("inspect", "schema", 1),
                      ("inspect", "schema"), ("inspect", "schema", True, "secret"),
                      ["inspect", "schema", True]):
            with self.subTest(event=event), self.assertRaises(ValueError):
                learn([event] + events(DATA[1:]))

    def test_bad_encoding_and_bad_progress_never_reach_callbacks(self):
        recipe = learn(events(DATA))
        for value, start in [("{", 0), ("{}", 0), (json.dumps(events(DATA)), 0),
                             (recipe, -1), (recipe, 4), (recipe, True), (recipe, 1.5)]:
            with self.subTest(value=value, start=start), self.assertRaises(ValueError):
                replay(value, start=start, allowed=self.fail, perform=self.fail,
                       verify=self.fail)
