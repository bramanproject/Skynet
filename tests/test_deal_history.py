from copy import deepcopy
import unittest

from pilots.deal_history import trace
from pilots.opportunity_fit import assess


def candidate(number):
    return dict(key=f"{number:064x}", topic="CRM", state="candidate",
                sources={"dev": "fresh", "contract": "fresh"})


def journal(card, *names):
    return [dict(key=card["key"], seq=i, at=10*i, event=name)
            for i, name in enumerate(names, 1)]


def score(history):
    return assess(card=candidate(0), source="dev", required={"audit"},
                  demonstrated={"audit"}, minutes=30, available=60,
                  history=history, as_of=100)


class DealHistory(unittest.TestCase):
    def test_translate_final_bids_for_existing_fit_without_counting_payments(self):
        raw, outcomes = [], []
        for i in range(21):
            card = candidate(i)
            events = journal(card, "talks", "won" if i <= 8 else "lost")
            raw.extend(events)
            outcomes.append(trace(card, "dev", events, as_of=100)["outcome"])
        self.assertEqual(score(raw)["sample"], 0)
        result = score(outcomes + outcomes)
        self.assertEqual(result["sample"], 20)  # current card and repeats excluded
        self.assertEqual(result["observed_rate"], 0.4)

    def test_exclusive_cutoff_and_distinct_axes(self):
        card = candidate(1)
        events = journal(card, "talks", "won", "partial", "started", "delivered",
                         "revision", "delivered", "accepted", "paid", "refunded")
        before = deepcopy((card, events))
        for at, bid, work, payment in (
            (10, "unknown", "unknown", "unknown"),
            (20, "talks", "unknown", "unknown"),
            (31, "won", "unknown", "partial"),
            (51, "won", "delivered", "partial"),
            (61, "won", "revision", "partial"),
            (81, "won", "accepted", "partial"),
            (91, "won", "accepted", "paid"),
            (101, "won", "accepted", "refunded"),
        ):
            row = trace(card, "dev", events[::-1] + events, as_of=at)
            self.assertEqual((row["bid"], row["work"], row["payment"]), (bid, work, payment))
            if bid == "won":
                self.assertEqual(row["outcome"], dict(key=card["key"], topic="CRM",
                                                       source="dev", closed=20, result="won"))
            else:
                self.assertIsNone(row["outcome"])
        self.assertEqual(before, (card, events))

    def test_prepayment_does_not_imply_delivery(self):
        card = candidate(2)
        events = journal(card, "talks", "won", "paid")
        events[-1]["at"] = events[-2]["at"]
        row = trace(card, "contract", events, as_of=21)
        self.assertEqual(row["payment"], "paid")
        self.assertEqual(row["work"], "unknown")
        self.assertEqual(row["outcome"]["source"], "contract")

    def test_refuse_gaps_conflicts_and_unrelated_records(self):
        card = candidate(3)
        a, b = journal(card, "talks", "won")
        for events in ([b], [a, b, dict(b, event="lost")], [a, dict(b, at=9)],
                       [dict(a, seq=True)], [a, dict(b, at=False)],
                       [a, dict(b, key=candidate(4)["key"])], [dict(a, extra="redacted")],
                       [dict(a, event="redacted")]):
            with self.assertRaises(ValueError) as error:
                trace(card, "dev", events, as_of=100)
            self.assertNotIn("redacted", str(error.exception))

    def test_refuse_invalid_progress(self):
        card = candidate(5)
        for names in ("won", "talks paid", "talks lost started", "talks lost won",
                      "talks won accepted", "talks won refunded", "talks won paid partial"):
            with self.assertRaises(ValueError):
                trace(card, "dev", journal(card, *names.split()), as_of=100)

    def test_frozen_intake_only(self):
        card = candidate(6)
        for change in (dict(state="conflict"), dict(state="inactive"), dict(state="rejected"),
                       dict(topic="redacted"), dict(key="bad"), dict(sources={"dev": "stale"})):
            with self.assertRaises(ValueError):
                trace(dict(card, **change), "dev", [], as_of=100)

    def test_future_changes_do_not_affect_a_past_snapshot(self):
        card = candidate(7)
        events = journal(card, "talks", "lost")
        later = dict(events[1], at=30, event="won")
        expected = trace(card, "dev", events, as_of=30)
        self.assertEqual(expected["outcome"]["result"], "lost")
        self.assertEqual(trace(card, "dev", events + [later], as_of=30), expected)
        with self.assertRaises(ValueError):
            trace(card, "dev", events + [later], as_of=31)
