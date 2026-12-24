"""Audit 17. Replay fictional reviewer outages after an estimate was drafted."""
from dataclasses import replace
from itertools import permutations
import unittest

from pilots.review_pair import ReviewPlan, plan_review
from pilots.route_trial import Profile, Task


WRITER = Profile(2, True, 2, 1000, 500, 2, 2)
FIRST = Profile(1, True, 3, 2000, 500, 1, 1)
BACKUP = replace(FIRST, slot=3, input_rate=2)
ROSTER = (FIRST, WRITER, BACKUP)


def trial(failed=(1,), limit=10, roster=ROSTER, **kwargs):
    return plan_review(Task(2, 800, 200), Task(3, 100, 300),
                       roster, {p.slot: p.slot for p in roster},
                       limit, failed, **kwargs)


class ReviewRecovery(unittest.TestCase):
    def test_completed_draft_and_failed_review_both_count(self):
        self.assertEqual(trial(()), ReviewPlan(2, 1, 3, 3))
        self.assertEqual(trial(), ReviewPlan(2, 3, 6, 4))
        self.assertIsNone(trial(limit=9))
        self.assertIsNone(trial((1, 3)))

    def test_replay_after_restart_and_cancel(self):
        for roster in permutations(ROSTER):
            self.assertEqual(trial(roster=roster), ReviewPlan(2, 3, 6, 4))
        self.assertIsNone(trial(cancelled=True))
        self.assertIsNone(trial((), cancelled=True))
        self.assertEqual(trial(), trial(failed=tuple([1])))

    def test_author_cannot_take_over_the_review(self):
        # The writer can also review but cannot check its own draft.
        writer = replace(WRITER, level=3, window=1400, output_rate=4)
        roster = (writer, FIRST, replace(BACKUP, level=4))
        plan = trial((), roster=roster)
        self.assertEqual(plan.author, 2)
        self.assertEqual(trial(roster=roster).reviewer, 3)

    def test_second_failure_spends_the_remaining_reserve_once(self):
        roster = ROSTER + (replace(BACKUP, slot=4),)
        self.assertEqual(trial((1, 3), 14, roster), ReviewPlan(2, 4, 10, 4))
        self.assertIsNone(trial((1, 3), 13, roster))
        self.assertIsNone(trial((1, 3, 4), 20, roster))

    def test_no_alias_or_insufficient_fallback(self):
        for change in (dict(available=False), dict(window=1399),
                       dict(max_reply=299), dict(level=2)):
            self.assertIsNone(trial(roster=(FIRST, WRITER, replace(BACKUP, **change))))
        self.assertIsNone(plan_review(Task(2, 800, 200), Task(3, 100, 300),
                                     ROSTER, {1: 1, 2: 2, 3: 2}, 10, (1,)))

    def test_history_must_match_each_selected_reviewer(self):
        for failures in ((1, 1), (2,), (3,), (True,), (1.0,), (1, 3, 2), [1]):
            with self.assertRaises(ValueError):
                trial(failures)
        with self.assertRaises(ValueError):
            trial(cancelled=0)
        with self.assertRaises(ValueError):
            trial((1, 3), limit=9)
        with self.assertRaises(ValueError):
            trial((1,), limit=5)
        self.assertIsNone(trial((), limit=5))
