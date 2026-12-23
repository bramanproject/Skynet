"""Offline acceptance examples defined independently of the search."""
import unittest

from pilots.quantity_rule import Rule, discover, encode, replay


# A: loose units, B: cartons, C: units per carton, D: rejects, E: shelf.
TRAIN = (
    (dict(A=5, B=2, C=12, D=1, E=9), 28),
    (dict(A=0, B=4, C=6, D=3, E=2), 21),
    (dict(A=4, B=0, C=8, D=2, E=3), 2),
)
CHECK = (
    (dict(E=1, D=8, C=3, B=2, A=2), 0),
    (dict(A=11, B=3, C=7, D=0, E=6), 32),
)


class QuantityRuleTests(unittest.TestCase):
    def test_from_missing_capability_to_reuse(self):
        # Selecting a single column cannot produce the first expected count.
        self.assertNotIn(TRAIN[0][1], TRAIN[0][0].values())
        result = discover(TRAIN, CHECK)
        self.assertEqual(result.status, "learned")
        self.assertEqual(result.rule(dict(C=10, A=1, E=99, D=4, B=3)), 27)
        self.assertEqual(result.rule.terms, ((1, ("A",)), (1, ("B", "C")), (-1, ("D",))))
        again = discover(TRAIN[::-1], CHECK, previous=result.rule)
        self.assertEqual(again.status, "reuse")
        self.assertIs(again.rule, result.rule)

    def test_different_task_and_no_training_rows_retained(self):
        # Sheet area minus rectangular cutout.
        samples = ((dict(A=8, B=6, C=2, D=3), 42),
                   (dict(A=9, B=4, C=1, D=2), 34),
                   (dict(A=7, B=7, C=3, D=4), 37))
        control = ((dict(A=9, B=5, C=2, D=6), 33),
                   (dict(A=10, B=4, C=5, D=2), 30))
        rule = discover(samples, control).rule
        samples[0][0].clear()
        self.assertEqual(rule(dict(D=4, C=3, B=7, A=12)), 72)
        self.assertNotIn("42", repr(rule))

    def test_control_cannot_resolve_ambiguous_training(self):
        train = ((dict(A=1, B=1), 1), (dict(A=2, B=2), 2), (dict(A=3, B=3), 3))
        result = discover(train, ((dict(A=4, B=9), 4), (dict(A=5, B=8), 5)))
        self.assertEqual((result.status, result.rule), ("ambiguous", None))

    def test_failed_check_preserves_original_but_returns_no_solution(self):
        original = discover(TRAIN, CHECK).rule
        bad = ((CHECK[0][0], 1), CHECK[1])
        result = discover(TRAIN, bad, previous=original)
        self.assertEqual((result.status, result.rule), ("failed_check", None))
        self.assertEqual(original(CHECK[0][0]), 0)

    def test_no_matching_function(self):
        train = ((dict(A=2, B=3), 99), (dict(A=3, B=4), 100), (dict(A=4, B=5), 101))
        result = discover(train, ((dict(A=5, B=6), 102), (dict(A=6, B=7), 103)))
        self.assertEqual((result.status, result.rule), ("unsupported", None))

    def test_reject_repeated_input_and_bad_schema(self):
        for row in (dict(reversed(list(TRAIN[0][0].items()))), CHECK[1][0],
                    dict(A=0), dict(CHECK[0][0], A=True), dict(CHECK[0][0], D="8")):
            with self.assertRaises(ValueError):
                discover(TRAIN, ((row, 0), CHECK[1]))
        with self.assertRaises(ValueError):
            discover(TRAIN, ((CHECK[0][0], False), CHECK[1]))
        with self.assertRaises(ValueError):
            discover(TRAIN * 30, CHECK)
        rule = discover(TRAIN, CHECK).rule
        with self.assertRaises(ValueError):
            rule(dict(CHECK[0][0], F=1))

    def test_shelf_only_change_does_not_count_as_an_independent_case(self):
        disguised = (dict(TRAIN[1][0], E=99), 21)
        with self.assertRaisesRegex(ValueError, "selected columns"):
            discover(TRAIN, (disguised, CHECK[1]))

    def test_replace_wrong_rule_only_after_independent_checks(self):
        simple = tuple((row, row["A"]) for row, _ in TRAIN + CHECK)
        original = discover(simple[:3], simple[3:]).rule
        self.assertEqual(original(TRAIN[0][0]), 5)
        improved = discover(TRAIN, CHECK, previous=original)
        self.assertEqual(improved.status, "learned")
        self.assertEqual(improved.rule(TRAIN[0][0]), 28)
        self.assertEqual(original(TRAIN[0][0]), 5)

    def test_round_trip_on_new_examples_without_search_or_sample_values(self):
        from unittest.mock import patch
        record = encode(discover(TRAIN, CHECK))
        self.assertEqual(record, "Q1:ABCDE:+A+BC-D")
        fresh = ((dict(A=7, B=8, C=9, D=5, E=1), 74),
                 (dict(A=2, B=4, C=3, D=9, E=0), 5))
        with patch("pilots.quantity_rule._expressions", side_effect=AssertionError):
            result = replay(record, fresh)
            self.assertEqual(encode(result), record)
            self.assertEqual(result.rule(dict(A=0, B=12, C=6, D=2, E=1)), 70)
            failed = replay(record.replace("-D", "+D"), fresh)
            self.assertIsNone(failed.rule)
            with self.assertRaises(ValueError):
                encode(failed)

    def test_deny_unsupported_previous_operations_even_when_outputs_match(self):
        rows = tuple((row, 2*row["A"]) for row, _ in TRAIN + CHECK)
        for terms in (((2, ("A",)),), ((1, ("A",)), (1, ("A",)))):
            rule = Rule(tuple("ABCDE"), terms)
            with self.assertRaises(ValueError):
                discover(rows[:3], rows[3:], previous=rule)

    def test_reject_damaged_records_and_repeated_exam(self):
        for record in ("Q2:ABCDE:+A+BC-D", "Q1:ABCDE:+A+CB-D", "Q1:ABCDE:+A+A",
                       "Q1:ABCED:+A", "Q1:ABCDE:+ABCD", "Q1:ABCDE:+Z",
                       "Q1:ABCDE:+A+BC-D\n", "Q1:ABCDE:+A()", None):
            with self.assertRaises(ValueError):
                replay(record, CHECK)
        repeated = (dict(CHECK[0][0], E=99), 0)
        with self.assertRaisesRegex(ValueError, "selected columns"):
            replay("Q1:ABCDE:+A+BC-D", (CHECK[0], repeated))
