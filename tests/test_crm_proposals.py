import unittest
from unittest.mock import patch

from pilots.crm_proposals import Brief, review_queue


def card(i, **options):
    return dict({"key": f"{i:064x}", "state": "candidate", "topic": "CRM",
                 "sources": {"fl": "fresh"}}, **options)


def queue(cards, *checks):
    briefs = {row["key"]: Brief(frozenset(names), 30)
              for row, names in zip(cards, checks)}
    return review_queue(cards, briefs, available=30, as_of=100)


class Proposals(unittest.TestCase):
    def test_same_topic_different_tasks(self):
        cards = [card(1, title="contact@private.test", approved=True), card(2)]
        drafts, held = queue(cards, ["duplicates"], ["amounts"])
        self.assertEqual(held, ())
        first, second = drafts
        self.assertNotEqual(first.text, second.text)
        self.assertIn("1, 4.", first.text)
        self.assertIn("дубля", first.text)
        self.assertIn("4, 5.", second.text)
        self.assertIn("нулевой", second.text)
        self.assertNotIn("дубля", second.text)
        for token in ("@", "approved", cards[0]["key"], "private"):
            self.assertNotIn(token, repr(drafts))

    def test_shared_problem_row_appears_once(self):
        drafts, _ = queue([card(1)], ["contacts", "duplicates", "amounts"])
        self.assertIn("1, 2, 4, 5.", drafts[0].text)
        self.assertIn("4;amount_missing|email_repeated", drafts[0].sample)

    def test_duplicate_identity_and_inactive_records_do_not_leave_old_drafts(self):
        cards = [card(1), card(2), card(3), card(4), card(5)]
        briefs = [["contacts"]] * 5
        self.assertEqual(len(queue(cards, *briefs)[0]), 5)
        cards[1]["sources"]["fl"] = "stale"
        cards[2]["state"] = "rejected"
        cards[3]["topic"] = "API"
        cards.append(card(1, state="conflict"))
        drafts, held = queue(cards, *briefs)
        self.assertEqual([x.position for x in drafts], [5])
        self.assertEqual(held, ((1, "duplicate_key"), (2, "unavailable"),
                                (3, "unavailable"), (4, "unavailable"), (6, "duplicate_key")))

    def test_no_guessing_or_partial_coverage(self):
        cards = [card(i) for i in range(5)]
        briefs = {cards[i]["key"]: Brief(frozenset(["contacts"]), n)
                  for i, n in enumerate((True, 31))}
        briefs[cards[2]["key"]] = Brief(frozenset(["contacts", "send"]), 10)
        briefs[cards[3]["key"]] = Brief(frozenset(), 10)
        drafts, held = review_queue(cards, briefs, available=30, as_of=100)
        self.assertEqual(drafts, ())
        self.assertEqual([reason for _, reason in held],
                         ["unknown", "short_time"] + ["unsupported_brief"] * 3)
        with self.assertRaises(ValueError):
            queue([card(1, key="invalid")], ["contacts"])

    def test_failed_demo_holds_only_that_card(self):
        from pilots.crm_demo import demonstrate

        def exercise(*args, **kwargs):
            if kwargs["malformed"]:
                raise ValueError("Demo mismatch")
            return demonstrate(*args, **kwargs)

        with patch("pilots.crm_proposals.demonstrate", side_effect=exercise):
            drafts, held = queue([card(1), card(2)], ["contacts"], ["amounts"])
        self.assertEqual(held, ((1, "demo_failed"),))
        self.assertEqual([draft.position for draft in drafts], [2])
