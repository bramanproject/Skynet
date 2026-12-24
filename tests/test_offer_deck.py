"""Local estimate and CRM findings for a single demonstration table."""
from io import BytesIO
import unittest

from pilots.offer_deck import export_offer, verify_offer
from test_checklist_export import _READY


OFFER = dict(records=28, flagged=7, repeats=4, contacts=2, amounts=3,
             base=99500, rate=1255, hours=24, revisions=1, revision=2)


class EstimateInput(unittest.TestCase):
    def test_strict_integer_bounds(self):
        for key, lower, upper in (("records", 1, 500), ("base", 0, 99999999),
                                  ("rate", 1, 999999), ("hours", 1, 720),
                                  ("revisions", 0, 9), ("revision", 1, 9999)):
            for value in (True, lower - 1, upper + 1, 1.0, "1"):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    export_offer(**(OFFER | {key: value}))

    def test_reject_impossible_overlap_and_non_integer_counts(self):
        for bad in (dict(flagged=5), dict(flagged=10), dict(flagged=29),
                    dict(repeats=1), dict(flagged=7.0), dict(contacts=True),
                    dict(contacts=-1), dict(amounts=8), dict(amounts=2.0)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                export_offer(**(OFFER | bad))


@unittest.skipUnless(_READY, "Local office tools required")
class OfferReadback(unittest.TestCase):
    def render(self, terms):
        from pypdf import PdfReader

        data = export_offer(**terms)
        self.assertEqual(export_offer(**terms), data)
        verify_offer(data, **terms)
        pages = PdfReader(BytesIO(data), strict=True).pages
        self.assertEqual(len(pages), 3)
        for page in pages:
            self.assertEqual(page.mediabox.width * 9, page.mediabox.height * 16)
            self.assertNotIn("/Annots", page)
        return [page.extract_text().splitlines() for page in pages]

    def test_overlapping_findings_and_exact_estimate(self):
        first, second, last = self.render(OFFER)
        self.assertIn("7", first)
        self.assertIn("21", first)
        self.assertIn("28", first)
        for number in ("4", "2", "3"):
            self.assertIn(number, second)
        for text in ("995,00 ₽", "28 × 12,55 ₽", "351,40 ₽", "1 346,40 ₽",
                     "24 ч", "1", "CSV, DOCX и PDF"):
            self.assertIn(text, last)
        for slide in (first, second, last):
            self.assertTrue(any("Демонстрация" in line and "2" in line for line in slide))

    def test_empty_findings_and_full_coverage_at_limits(self):
        zero = OFFER | dict(records=1, flagged=0, repeats=0, contacts=0, amounts=0,
                            base=0, rate=1, hours=1, revisions=0, revision=1)
        self.assertIn("0,01 ₽", self.render(zero)[2])
        high = dict(records=500, flagged=500, repeats=499, contacts=1, amounts=500,
                    base=99999999, rate=999999, hours=720, revisions=9, revision=9999)
        self.assertIn("5 999 994,99 ₽", self.render(high)[2])

    def test_reject_altered_or_stale_offer(self):
        data = export_offer(**OFFER)
        for damaged in (None, bytearray(data), b"%PDF-1.4", data[:-20], data + b"note"):
            with self.assertRaises(ValueError):
                verify_offer(damaged, **OFFER)
        for difference in (dict(revision=1), dict(hours=25), dict(revisions=2),
                           dict(flagged=8), dict(rate=1256, base=99472)):
            with self.subTest(difference=difference), self.assertRaises(ValueError):
                verify_offer(data, **(OFFER | difference))
