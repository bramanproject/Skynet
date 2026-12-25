from importlib.util import find_spec
from io import BytesIO
from unittest.mock import patch
import unittest

from pilots.offer_deck import export_offer
from pilots.offer_preview import covers
from test_checklist_export import _READY

TERMS = dict(records=4, flagged=2, repeats=2, contacts=0, amounts=1, base=30000,
             rate=1255, hours=12, revisions=2, revision=1)


class FormatPolicy(unittest.TestCase):
    def test_no_implicit_sizes_or_stretching(self):
        for widths in ((), (720,), (2048,), (960.0,), (1280, 1280), (True,), [1280]):
            with self.subTest(widths=widths), self.assertRaises(ValueError):
                covers(b"", TERMS, widths)


@unittest.skipUnless(_READY and find_spec("pypdfium2"), "Preview tools unavailable")
class Covers(unittest.TestCase):
    def test_only_own_verified_draft_can_be_rendered(self):
        data = export_offer(**TERMS)
        with patch("pypdfium2.PdfDocument") as open_pdf:
            for other in (data + b"modified", export_offer(**(TERMS | dict(hours=11)))):
                with self.assertRaises(ValueError):
                    covers(other, TERMS, (960,))
            open_pdf.assert_not_called()

    def test_exact_opaque_sizes_and_proportions(self):
        from PIL import Image
        result = covers(export_offer(**TERMS), TERMS, (960, 1280, 1920))
        for width in (960, 1280, 1920):
            height = width * 9 // 16
            with Image.open(BytesIO(result[f"cover-{width}x{height}.png"])) as preview:
                self.assertEqual((preview.size, preview.mode), ((width, height), "RGB"))
                self.assertNotIn("transparency", preview.info)
                # The circular chart at (744, 257) must retain its aspect ratio.
                mask = preview.crop((width * 3 // 5, 0, width, height * 4 // 5))
                ink = mask.getpixel((0, 0))
                self.assertEqual(ink, (16, 47, 64))
                from PIL import ImageChops
                # Measure below the header, where only the chart is painted.
                top = height // 5
                chart = mask.crop((0, top, mask.width, mask.height))
                left, y1, right, y2 = ImageChops.difference(
                    chart, Image.new("RGB", chart.size, ink)).getbbox()
                self.assertLessEqual(abs(right - left - (y2 - y1)), 2)
                self.assertLessEqual(abs(right - left - 270 * width / 960), 2)
