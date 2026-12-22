import json
import unittest

from pilots.crm_audit import audit
from pilots.crm_recheck import compare, from_json


BASE = "id;email;amount\n001;a@example.test;5\n002;b@example.test;8"


class Recheck(unittest.TestCase):
    def test_two_clean_audits_can_hide_loss_and_a_changed_amount(self):
        for data in (b"email;amount\na@example.test;5\nb@example.test;8",
                     b"email;amount\na@example.test;50"):
            self.assertNotIn("invalid", audit(data))
            self.assertEqual(audit(data).count(";ok"), data.count(b"\n"))
        result = compare(BASE, "id;email;amount\n001;a@example.test;50")
        self.assertEqual(result["removed"], [2])
        self.assertEqual(result["changes"], [
            dict(before=1, after=1, fields=["amount"], cleared=[], new=[], remaining=[])])
        self.assertTrue(result["needs_review"])

    def test_order_and_equivalent_formatting(self):
        other = "\ufeffamount;id;email\n8,00;002;B@example.test\n5.0;001;a@example.test"
        result = from_json(json.dumps([BASE, other]).encode())
        self.assertFalse(result["needs_review"])
        self.assertEqual(result["matched"], 2)
        self.assertEqual(result["changes"], [])

    def test_fixed_invalid_fields_and_new_fault(self):
        old = "id;email;amount\n01;a@example.test;0\n1;bad;8"
        fixed = "id;email;amount\n1;b@example.test;8\n01;a@example.test;3"
        report = compare(old, fixed)
        self.assertEqual([r["cleared"] for r in report["changes"]],
                         [["amount_invalid"], ["email_format"]])
        self.assertTrue(report["needs_review"])  # Format alone cannot prove the replacement.
        reverse = compare(fixed, old)
        self.assertTrue(reverse["needs_review"])
        self.assertEqual(reverse["changes"][0]["new"], ["email_format"])

    def test_duplicate_removed_is_not_a_clean_correction(self):
        old = "id;email;amount\nA;a@example.test;1\nB;A@example.test;2"
        result = compare(old, "id;email;amount\nA;a@example.test;1")
        self.assertEqual(result["removed"], [2])
        self.assertTrue(result["needs_review"])
        self.assertEqual(result["changes"][0]["cleared"], ["email_repeated"])

    def test_added_and_remaining_rows_show_no_values(self):
        old = BASE + "\nPrivateId;bad;0"
        result = compare(old, old + "\nNewKey;extra@example.test;90075")
        self.assertTrue(result["needs_review"])
        self.assertEqual(result["changes"][0]["remaining"], ["amount_invalid", "email_format"])
        self.assertEqual(result["added"], [4])
        for token in ("PrivateId", "NewKey", "@", "90075", "bad"):
            self.assertNotIn(token, json.dumps(result))

    def test_valid_contact_change_needs_review(self):
        self.assertEqual(compare(BASE, BASE.replace("a@", "c@"))["changes"][0]["fields"],
                         ["email"])

    def test_refuse_ambiguous_or_incomplete_snapshots(self):
        for data in ("", "id;email;amount", BASE.replace("002", "001"),
                     BASE.replace("001", ""), BASE + "\n3;x", BASE.replace("id;", "email;"),
                     BASE.replace("001", " A "), BASE + "\n\x00;x;1", BASE + "\n\"3;x;5"):
            with self.assertRaises(ValueError):
                compare(BASE, data)
        for data in (b"{}", b"[]", b'["x", 2]', b"not-json"):
            with self.assertRaises(ValueError):
                from_json(data)
