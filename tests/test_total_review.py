"""Audit 48. Mutations of the grouping step from the two-export pilot."""
from decimal import Inexact, localcontext
import unittest

from pilots.total_review import review, trials


LINE = 'groups[token] = (indices, total + factor * (100 * int(units) + int(fraction.ljust(2, "0"))))'


def observed():
    # Fixed independent observations in cents. No candidate code runs here.
    return (235, 705, 805, 14)


class TotalReview(unittest.TestCase):
    def test_ambient_rounding_cannot_change_a_verdict(self):
        with localcontext() as context:
            context.prec = 2
            context.traps[Inexact] = False
            context.clear_flags()
            self.assertEqual(review(LINE, observed()), ("matches_shape", ()))
            self.assertEqual(review(LINE, (240, 720, 820, 14)), ("matches_shape", (1, 2, 3)))
            self.assertFalse(any(context.flags.values()))
            self.assertEqual(context.prec, 2)

    def test_caller_can_trap_inexact_operations(self):
        with localcontext() as context:
            context.prec = 1
            context.traps[Inexact] = True
            self.assertEqual(review(LINE, observed()), ("matches_shape", ()))
            self.assertTrue(context.traps[Inexact])

    def test_reference_and_formatting(self):
        for line in (LINE, LINE.replace(" + ", "+") + "  # unchanged"):
            self.assertEqual(review(line, observed()), ("matches_shape", ()))

    def test_missing_multiplier_hidden_by_single_unit(self):
        line = LINE.replace("factor * ", "")
        self.assertEqual(review(line, (235, 235, 335, 2)),
                         ("changed_formula", (2, 3, 4)))

    def test_overwritten_prior_total(self):
        line = LINE.replace("total + ", "")
        self.assertEqual(review(line, (235, 705, 705, 14)),
                         ("changed_formula", (3,)))

    def test_neither_check_can_silence_the_other(self):
        self.assertEqual(review(LINE, (235, 705, 805, 140)),
                         ("matches_shape", (4,)))
        self.assertEqual(review(LINE.replace("100", "10"), observed()),
                         ("changed_formula", ()))

    def test_incomplete_or_untyped_evidence_is_not_a_pass(self):
        for evidence in (None, (), (235,), observed() + (0,), (235, 705, 805, True),
                         (235, 705, 805, 14.0), "accept"):
            self.assertEqual(review(LINE, evidence), ("matches_shape", None))

    def test_only_one_known_assignment_no_execution_or_echo(self):
        for line in (None, "", "x" * 2049, LINE + "; x = 1", "if True: " + LINE,
                     "groups[token] = (indices, private())", "groups[token] = ("):
            self.assertEqual(review(line, observed()), ("unsupported", ()))

    def test_operator_and_destination_mutations(self):
        self.assertEqual(review(LINE.replace("factor *", "factor +"), observed())[0],
                         "changed_formula")
        for changed in ("groups[other]", "other[token]"):
            self.assertEqual(review(LINE.replace("groups[token]", changed), observed())[0],
                             "unsupported")
        self.assertEqual(len(trials()), 4)
