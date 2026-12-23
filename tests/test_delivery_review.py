import unittest

from pilots.deal_history import trace
from pilots.delivery_review import measure, pending_reviews


def order(number, *events):
    card = dict(key=f"{number:064x}", topic="CRM", state="candidate",
                sources={"dev": "fresh", "contract": "fresh"})
    rows = [dict(key=card["key"], seq=i, at=at, event=name)
            for i, (at, name) in enumerate(((1, "talks"), (2, "won"), *events), 1)]
    return card, "dev", rows


class DeliveryReview(unittest.TestCase):
    def test_equal_snapshots_hide_a_second_handoff(self):
        first = order(1, (4, "started"), (20, "delivered"))
        second = order(1, (4, "started"), (6, "delivered"), (30, "revision"),
                       (38, "delivered"))
        self.assertEqual(trace(*first, as_of=40), trace(*second, as_of=40))
        self.assertEqual(measure(*first, as_of=40)["age"], 20)
        self.assertEqual(measure(*second, as_of=40), dict(
            stage="review", age=2, deliveries=2, revisions=1,
            seconds=dict(before_start=2, initial=2, review=26, revision=8)))

    def test_cutoff_payment_and_retries_do_not_move_handoff(self):
        card, source, rows = order(2, (2, "started"), (8, "delivered"), (10, "paid"),
                                   (11, "accepted"), (20, "refunded"))
        entry = card, source, rows[::-1] + rows
        self.assertEqual(pending_reviews([entry], as_of=11), ((1, 3, 1),))
        self.assertEqual(pending_reviews([entry], as_of=12), ())
        done = measure(*entry, as_of=12)
        self.assertEqual(done, measure(*entry, as_of=100))
        self.assertIsNone(done["age"])
        self.assertEqual(sum(done["seconds"].values()), 9)

    def test_pending_order_uses_latest_wait_only(self):
        entries = [order(1, (3, "started"), (5, "delivered"), (29, "revision"),
                         (33, "delivered")),
                   order(2, (4, "started"), (20, "delivered")),
                   order(3, (5, "started"), (10, "delivered"), (11, "revision")),
                   order(4, (5, "started"), (20, "delivered")),
                   order(5, (7, "paid"))]
        self.assertEqual(pending_reviews(entries, as_of=40), ((2, 20, 1), (4, 20, 1), (1, 7, 2)))
        self.assertIsNone(measure(*entries[0], as_of=2))
        self.assertEqual(measure(*entries[4], as_of=40)["stage"], "before_start")
        self.assertEqual(measure(*entries[2], as_of=40)["age"], 29)

    def test_duplicates_invalid_transitions_and_unknown_cutoffs(self):
        entry = order(1, (4, "started"), (20, "delivered"))
        for batch in ([entry, (entry[0], "contract", entry[2])],
                      [entry, order(2, (4, "accepted"))], [entry] * 101, [()]):
            with self.assertRaises(ValueError):
                pending_reviews(batch, as_of=30)
        with self.assertRaises(ValueError):
            pending_reviews([], as_of=True)
