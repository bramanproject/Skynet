"""Audit 17. All units and profiles are fictional."""
from dataclasses import replace
from itertools import permutations
import unittest

from pilots.route_trial import Profile, Task, compare


SUMMARY = Task(level=1, prompt=900, reply=100)
REVIEW = Task(level=3, prompt=900, reply=100)
SMALL = Profile(1, True, 1, 1000, 100, 1, 2)
LARGE = Profile(2, True, 3, 4000, 1000, 3, 7)


class RouteTrial(unittest.TestCase):
    def test_summary_and_cross_check_need_different_capacity(self):
        profiles = [SMALL, LARGE]
        self.assertEqual(compare(SUMMARY, profiles, 4).slot, 1)
        self.assertEqual(compare(REVIEW, profiles, 4).slot, 2)
        blocked = compare(REVIEW, profiles, 3)
        self.assertIsNone(blocked.slot)
        self.assertEqual(blocked.reasons, ((1, "complexity"), (2, "cost")))

    def test_low_input_rate_can_hide_expensive_output(self):
        verbose = Task(level=2, prompt=100, reply=900)
        costly = replace(LARGE, slot=3, input_rate=1, output_rate=20)
        result = compare(verbose, [costly, LARGE], 30)
        self.assertEqual((result.slot, result.units), (2, 1 + 7))

    def test_fractional_units_and_reply_reserve(self):
        self.assertEqual(compare(SUMMARY, [SMALL], 2).units, 2)
        self.assertIsNone(compare(SUMMARY, [SMALL], 1).slot)
        short = replace(SMALL, window=999)
        self.assertEqual(compare(SUMMARY, [short], 10).reasons, ((1, "context"),))
        limited = replace(SMALL, max_reply=99)
        self.assertEqual(compare(SUMMARY, [limited], 10).reasons, ((1, "reply"),))

    def test_zero_allowance_and_unavailable_profile(self):
        local = replace(LARGE, slot=4, input_rate=0, output_rate=0)
        self.assertEqual(compare(REVIEW, [local], 0).slot, 4)
        offline = replace(local, available=False)
        self.assertEqual(compare(REVIEW, [offline, LARGE], 0).reasons,
                         ((2, "cost"), (4, "offline")))
        self.assertIsNone(compare(REVIEW, [], 0).slot)

    def test_equal_cost_prefers_smallest_sufficient_level_then_slot(self):
        higher = replace(SMALL, level=2, slot=4)
        for group in permutations((higher, SMALL, replace(SMALL, slot=3))):
            self.assertEqual(compare(SUMMARY, group, 2).slot, 1)

    def test_unknown_values_never_mean_free_or_enabled(self):
        for profile in (replace(SMALL, input_rate=None), replace(SMALL, output_rate=-1),
                        replace(SMALL, output_rate=1.5), replace(SMALL, available=1),
                        replace(SMALL, level=True), replace(SMALL, slot="text")):
            with self.assertRaises(ValueError):
                compare(SUMMARY, [profile], 5)
        for invalid in (None, -1, True, 0.1):
            with self.assertRaises(ValueError):
                compare(REVIEW, [LARGE], invalid)
        with self.assertRaises(ValueError):
            compare(REVIEW, [LARGE, LARGE], 6)
        with self.assertRaises(ValueError):
            compare(replace(REVIEW, reply=0), [LARGE], 6)
