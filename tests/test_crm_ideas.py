import json
import unittest

from pilots.crm_audit import audit
from pilots.crm_ideas import shortlist


def sample(order, revision, rows):
    return [order, revision, audit(b"email;amount\n" + rows)]


class RecurringProblems(unittest.TestCase):
    def test_one_large_order_is_not_recurring_demand(self):
        big = sample(83101, 1, b"same@example.test;5\n" * 500)
        left = sample(83102, 1, b"x@example.test;0\n")
        right = sample(83103, 1, b"y@example.test;-1\n")
        self.assertEqual(big[2].count("email_repeated"), 500)
        result = shortlist([big, left, big, right])
        self.assertEqual(result["orders"], 3)
        self.assertEqual([x["code"] for x in result["ideas"]], ["amount_invalid"])
        self.assertEqual(result["ideas"][0]["orders"], 2)
        for marker in ("83101", "83102", "83103", "example.test", "record;checks"):
            self.assertNotIn(marker, json.dumps(result))

    def test_correction_supersedes_even_out_of_order(self):
        a = sample(1, 1, b";3")
        b = sample(2, 1, b";4")
        fixed = sample(1, 2, b"x@example.test;3")
        self.assertEqual(len(shortlist([a, b])["ideas"]), 1)
        self.assertEqual(shortlist([fixed, b, a]), {"orders": 2, "ideas": []})
        self.assertEqual(shortlist([fixed, b, a]), shortlist([a, fixed, b]))

    def test_rank_by_order_count_then_code(self):
        rows = [sample(i, 1, b";\n;\n") for i in (1, 2)]
        rows.append(sample(3, 1, b";5"))
        rows.append(sample(4, 1, b"ok@example.test;2"))
        result = shortlist(rows)
        self.assertEqual(result["orders"], 4)
        self.assertEqual([(i["code"], i["orders"], i["rows"]) for i in result["ideas"]],
                         [("email_missing", 3, 5), ("amount_missing", 2, 4)])
        self.assertEqual(shortlist(rows[:2])["ideas"][0]["code"], "amount_missing")

    def test_ambiguous_revision_even_if_superseded(self):
        a = sample(1, 1, b";2")
        b = sample(1, 1, b"x@example.test;2")
        c = sample(1, 2, b"x@example.test;3")
        for history in ([a, b, c], [c, b, a]):
            with self.assertRaises(ValueError):
                shortlist(history)

    def test_reject_raw_or_inconsistent_records(self):
        valid = sample(1, 1, b";2")
        for bad in ("email;amount\nx@example.test;1", "record;checks",
                    "record;checks\n2;ok", "record;checks\n1;email_repeated",
                    "record;checks\n1;email_format|email_missing",
                    "record;checks\n1;amount_invalid|amount_invalid",
                    "record;checks\n1;unknown"):
            with self.assertRaises(ValueError):
                shortlist([valid, [2, 1, bad]])
        for data in ([[True, 1, valid[2]]], [[2, 0, valid[2]]], [valid * 2],
                     [valid] * 101, None):
            with self.assertRaises(ValueError):
                shortlist(data)
        self.assertEqual(shortlist([]), {"orders": 0, "ideas": []})

    def test_loss_of_rows_is_distinguishable_from_a_correction(self):
        old = sample(83101, 1, b";3\nx@example.test;5")
        other = sample(83102, 1, b";4")
        removed = sample(83101, 2, b"x@example.test;5")
        corrected = sample(83101, 2, b"y@example.test;3\nx@example.test;5")
        lost = shortlist([removed, other, old, removed])
        self.assertNotEqual(lost, shortlist([old, other, corrected]))
        self.assertEqual(lost, {"orders": 2, "ideas": [], "shorter_orders": 1})
        self.assertNotIn("83101", json.dumps(lost))
        self.assertEqual(shortlist([old, other, removed]), lost)

    def test_partial_recovery_and_restoration(self):
        old = sample(1, 1, b";1\n;2\n;3")
        short = sample(1, 2, b";1")
        partial = sample(1, 3, b";1\n;2")
        other = sample(2, 1, b";4")
        restored = sample(1, 4, b";1\n;2\n;3")
        result = shortlist([short, other, partial, old])
        self.assertEqual(result["shorter_orders"], 1)
        self.assertEqual(result["ideas"][0]["rows"], 3)
        self.assertNotIn("shorter_orders", shortlist([restored, short, other, old]))
