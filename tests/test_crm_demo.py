"""Audit 66. Demonstrations are local and contain only invented rows."""
import unittest
from unittest.mock import patch

from pilots.crm_demo import demonstrate


class Demo(unittest.TestCase):
    def test_import_with_two_groups_and_overlapping_faults(self):
        report = demonstrate(8, repeats=((1, 4, 7), (2, 8)), malformed=(3,),
                             missing_amount=(4, 6), invalid_amount=(5,))
        self.assertEqual(report, (
            "record;checks\n1;email_repeated\n2;email_repeated\n3;email_format\n"
            "4;amount_missing|email_repeated\n5;amount_invalid\n6;amount_missing\n"
            "7;email_repeated\n8;email_repeated\n"))
        self.assertNotIn("@", report)

    def test_another_brief_and_boundaries(self):
        self.assertEqual(demonstrate(1), "record;checks\n1;ok\n")
        report = demonstrate(500, malformed=(499,), invalid_amount=(499,))
        self.assertEqual(len(report.splitlines()), 501)
        self.assertTrue(report.endswith("499;email_format|amount_invalid\n500;ok\n"))

    def test_ambiguous_or_impossible_brief_rejected_before_audit(self):
        with patch("pilots.crm_demo.audit") as audit:
            for args in (dict(repeats=((1,),)), dict(repeats=((1, 2), (2, 3))),
                         dict(repeats=((2, 3),), malformed=(3,)), dict(malformed=(0,)),
                         dict(malformed=(True,)), dict(malformed=(1, 1)),
                         dict(missing_amount=(3,), invalid_amount=(3,)),
                         dict(invalid_amount=(4,)), dict(repeats="text")):
                with self.subTest(args=args), self.assertRaises(ValueError):
                    demonstrate(3, **args)
            for size in (True, 0, 501, "3"):
                with self.assertRaises(ValueError):
                    demonstrate(size)
            audit.assert_not_called()

    def test_bad_output_is_never_returned(self):
        for response in ("record;checks\n1;ok\n", "unexpected extra data"):
            with patch("pilots.crm_demo.audit", return_value=response):
                with self.assertRaisesRegex(ValueError, "^Demo mismatch$"):
                    demonstrate(1, missing_amount=(1,))
