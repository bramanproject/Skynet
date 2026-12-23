from dataclasses import replace
from itertools import permutations
import unittest

from pilots.review_pair import Pair, select_pair
from pilots.route_trial import Profile, Task, compare


DRAFT = Task(2, 800, 200)
CHECK = Task(3, 100, 300)
EXPERT = Profile(1, True, 3, 2000, 500, 1, 1)
WRITER = Profile(2, True, 2, 1000, 500, 2, 2)
FAMILIES = {1: 10, 2: 20}


def simulate(profiles=(EXPERT, WRITER), units=6, families=FAMILIES):
    return select_pair(DRAFT, CHECK, profiles, families, units)


class ReviewPair(unittest.TestCase):
    def test_greedy_author_leaves_no_reviewer(self):
        greedy = compare(DRAFT, [EXPERT, WRITER], 6)
        self.assertEqual(greedy.slot, 1)
        self.assertIsNone(compare(Task(3, 1100, 300), [WRITER], 6-greedy.units).slot)
        self.assertEqual(simulate(), Pair(2, 1, 3, 3))
        self.assertIsNone(simulate(units=5))

    def test_reviewer_needs_instructions_input_draft_and_reply(self):
        self.assertIsNone(simulate([replace(EXPERT, window=1399), WRITER]))
        self.assertEqual(simulate([replace(EXPERT, window=1400), WRITER]), Pair(2, 1, 3, 3))
        self.assertIsNone(simulate([replace(EXPERT, max_reply=299), WRITER]))
        self.assertIsNone(simulate([replace(EXPERT, available=False), WRITER]))

    def test_aliases_are_not_independent_and_no_single_slot_fallback(self):
        self.assertIsNone(simulate(families={1: 7, 2: 7}))
        self.assertIsNone(simulate([EXPERT], families={1: 7}))
        self.assertIsNone(simulate([], families={}))

    def test_minimum_joint_cost_not_first_feasible_assignment(self):
        # Both can review. High input rate on 1 matters more on the longer review.
        first = replace(EXPERT, input_rate=5, output_rate=1)
        second = replace(EXPERT, slot=2, input_rate=1, output_rate=1)
        self.assertEqual(compare(DRAFT, [first, second], 30).slot, 2)
        # 1 then 2 costs 5 + 3, 2 then 1 costs 2 + 7.
        self.assertEqual(simulate([first, second], 30), Pair(1, 2, 5, 3))

    def test_stable_ties_and_zero_rates(self):
        group = [replace(EXPERT, slot=n, input_rate=0, output_rate=0) for n in (1, 2, 3)]
        for order in permutations(group):
            self.assertEqual(simulate(order, 0, {1: 1, 2: 1, 3: 2}), Pair(1, 3, 0, 0))

    def test_unknown_data_cannot_supply_a_family_or_capacity(self):
        for labels in ({1: 1}, {1: 1, 2: True}, {True: 1, 2: 2}, {1: 1, 3: 2}):
            with self.assertRaises(ValueError):
                simulate(families=labels)
        for bad in (replace(CHECK, prompt=True), replace(CHECK, reply=0)):
            with self.assertRaises(ValueError):
                select_pair(DRAFT, bad, [EXPERT, WRITER], FAMILIES, 6)
        with self.assertRaises(ValueError):
            simulate([EXPERT, EXPERT])
