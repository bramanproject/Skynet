import unittest
from pathlib import Path

from pilots.crm_audit import audit, MAX_BYTES


class Audit(unittest.TestCase):
    def test_example_and_redaction(self):
        sample = Path(__file__).resolve().parents[1] / "pilots/crm_example.csv"
        result = audit(sample.read_bytes())
        self.assertEqual(result.splitlines(), ["record;checks","1;ok","2;email_format",
            "3;email_repeated","4;amount_missing","5;ok","6;ok","7;email_repeated","8;ok"])

    def test_no_echo_or_formula(self):
        report = audit(b'email;amount\n=secret;-1\n;0\n;1.001\n')
        self.assertNotIn("secret", report)
        self.assertNotIn("repeated", report)
        self.assertEqual(report.count("amount_invalid"), 3)

    def test_bom_and_decimal(self):
        self.assertIn("1;ok", audit(b'\xef\xbb\xbfemail;amount\r\na@example.test;0,01\r\n'))

    def test_bad_inputs(self):
        for raw in (b"name;amount\n", b"email;amount\n", b"email;amount\nx;1;y",
                    b"x"*(MAX_BYTES+1), b"email;amount\n"+b"a;1\n"*501):
            with self.assertRaises(ValueError):
                audit(raw)
