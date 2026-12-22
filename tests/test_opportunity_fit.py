"""Audit 64. Synthetic rows shaped like opportunity_book.project records."""
from unittest import TestCase

from pilots.opportunity_fit import assess


def order(number, **changes):
    return dict(dict(key=f"{number:064x}", topic="Таблицы", state="candidate",
                     sources={"fl": "fresh", "wl": "inactive"}), **changes)


def outcome(number, **changes):
    return dict(dict(key=f"{number:064x}", topic="Таблицы", source="fl",
                     result="won" if number % 4 == 0 else "lost", closed=80), **changes)


def check(history=(), **changes):
    args = dict(card=order(0), source="fl", required={"sum", "join"},
                demonstrated={"sum", "join"}, minutes=60, available=60, as_of=100)
    args.update(changes)
    return assess(history=history, **args)


class Fit(TestCase):
    def setUp(self):
        self.history = [outcome(i) for i in range(1, 41)]

    def test_capacity_is_independent_of_past_wins(self):
        fit = check(self.history)
        late = check(self.history, available=59)
        missing = check(self.history, demonstrated={"sum"})
        self.assertEqual((fit["fit"], late["fit"], missing["fit"]),
                         ("feasible", "short_time", "missing_skill"))
        for row in (fit, late, missing):
            self.assertEqual(row["sample"], 40)
            self.assertEqual(row["observed_rate"], 0.25)
            lo, hi = row["interval"]
            self.assertAlmostEqual(lo, 0.142, places=3)
            self.assertAlmostEqual(hi, 0.402, places=3)

    def test_no_percentage_from_small_or_repeated_history(self):
        for history in ([], self.history[:19], self.history[:1] * 100):
            row = check(history)
            self.assertEqual(row["fit"], "feasible")
            self.assertIsNone(row["observed_rate"])
            self.assertIsNone(row["interval"])

    def test_only_prior_resolved_same_market_and_topic(self):
        extras = [outcome(0), outcome(41, source="wl"), outcome(42, topic="CRM"),
                  outcome(43, closed=101), outcome(44, closed=100),
                  outcome(45, result="pending"), outcome(46, closed=True),
                  outcome(47, result="rejected"), {}, None]
        self.assertEqual(check(self.history + extras), check(self.history))

    def test_conflicting_outcomes_excluded_in_either_order(self):
        rows = self.history + [outcome(4, result="lost"), outcome(4), outcome(3)]
        self.assertEqual(check(rows), check(reversed(rows)))
        self.assertEqual(check(rows)["sample"], 39)
        self.assertEqual(check(rows)["observed_rate"], 9 / 39)

    def test_suppress_unusable_cards(self):
        for card in (order(1, state="conflict"), order(1, state="rejected"),
                     order(1, state="inactive"), order(1, sources={"fl": "stale"}),
                     order(1, key=""), order(1, topic=None), {}):
            row = check(self.history, card=card)
            self.assertEqual(row["fit"], "unavailable")
            self.assertIsNone(row["observed_rate"])

    def test_unknown_scope_and_privacy(self):
        for args in (dict(minutes=True), dict(available=None), dict(required=set()),
                     dict(required="join"), dict(demonstrated=None), dict(minutes=-1)):
            self.assertEqual(check(**args)["fit"], "unknown")
        self.assertEqual(check(available=0)["fit"], "short_time")
        private = order(0, note="internal")
        self.assertEqual(check(self.history, card=private), check(self.history))
        self.assertEqual(set(check()), {"fit", "sample", "observed_rate", "interval"})

    def test_second_service_and_sample_boundary(self):
        rows = [outcome(i, topic="CRM", result="won") for i in range(1, 21)]
        args = dict(card=order(0, topic="CRM"), required={"deduplicate"},
                    demonstrated={"deduplicate"}, minutes=15)
        self.assertIsNone(check(rows, as_of=80, **args)["observed_rate"])
        result = check(rows, as_of=81, **args)
        self.assertEqual(result["observed_rate"], 1.0)
        self.assertLess(result["interval"][0], 0.85)
        self.assertEqual(result["interval"][1], 1.0)
        losses = [dict(row, result="lost") for row in rows]
        self.assertEqual(check(losses, **args)["interval"][0], 0.0)
