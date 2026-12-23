"""Independent checks for preserving CSV formats after skill promotion."""
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from pilots.crm_audit import audit
from skynet_runtime import skill_cycle as cycle


class Recertification(unittest.TestCase):
    def test_promoted_profile_preserves_decimal_comma_and_duplicate_flags(self):
        for newline in (b"\r", b"\n", b"\r\n"):
            with self.subTest(newline=newline):
                raw = newline.join((b"email;amount", b"one@example.test;77,10",
                                    b"ONE@example.test;0"))
                expected = ("record;checks\n1;email_repeated\n"
                            "2;amount_invalid|email_repeated\n")
                self.assertEqual(audit(raw), expected)
                self.assertEqual(audit(cycle.normalize(raw, 7)), expected)

    def test_reordered_tab_export_with_cr_and_quoted_decimal(self):
        raw = 'Сумма сделки\tЭлектронная почта\r"0,25"\ttwo@example.test\r'
        self.assertEqual(cycle.normalize(raw.encode("utf-8-sig"), 7),
                         b"email;amount\r\ntwo@example.test;0,25\r\n")

    def test_mixed_delimiters_in_header_are_still_rejected(self):
        with self.assertRaises(ValueError):
            cycle.normalize(b"email;amount,other\ra@example.test;1", 7)

    def test_cr_only_regression_blocks_promotion_and_triggers_rollback(self):
        day = datetime(2026, 12, 23, tzinfo=timezone.utc)
        first = cycle.advance({}, day)
        self.assertEqual(cycle.active(first), 7)
        original = cycle.normalize

        def without_cr(raw, profile):
            if profile and b"\r" in raw and b"\n" not in raw:
                raise ValueError
            return original(raw, profile)

        with patch.object(cycle, "normalize", without_cr):
            second = cycle.advance(first, day + timedelta(days=1))
            self.assertEqual(second["action"], "rollback")
            self.assertEqual(cycle.active(second), 0)
            self.assertEqual(cycle.advance({}, day)["action"], "reject")
        third = cycle.advance(second, day + timedelta(days=2))
        self.assertEqual(cycle.active(third), 7)
        self.assertEqual(third["passed"], third["tested"])
