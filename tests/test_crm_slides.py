import csv
import re
import unittest
from unittest.mock import patch

from pilots.crm_slides import slides


class CRMDeck(unittest.TestCase):
    def test_five_findings_three_rows(self):
        page = slides(b"email;amount\na@example.test;5\nA@example.test;0\n;\n")
        self.assertIn("<strong>3 из 3</strong>", page)
        self.assertEqual(re.findall(r"<b>(\d+)</b>", page), ["1", "0", "2", "1", "1"])
        self.assertIn("width:66.67%", page)
        self.assertIn("несколько заказов", page)
        self.assertEqual(page.count("<section>"), 3)

    def test_clean_still_requires_source_check(self):
        page = slides(b"email;amount\nx@example.test;2,40")
        self.assertIn("<strong>0 из 1</strong>", page)
        self.assertIn("полноту выгрузки", page)
        self.assertNotIn("После исправлений", page)
        self.assertNotIn("повторяющиеся адреса", page)

    def test_no_row_values_or_active_markup(self):
        a = slides(b'email;amount\n"<script>hidden</script>";787878\nx@example.test;3')
        b = slides(b"email;amount\nbad;4\nother@example.test;1")
        self.assertEqual(a, b)
        for word in ("hidden", "<script", "787878", "example.test", "http:"):
            self.assertNotIn(word, a)
        self.assertIn("Сверить пустые", a)
        self.assertNotIn("Сверить суммы", a)

    def test_upper_bound(self):
        data = b"email;amount\n" + b";\n" * 500
        self.assertIn("<strong>500 из 500</strong>", slides(data))
        with self.assertRaises(ValueError):
            slides(data + b";\n")

    def test_refuse_bad_inputs_and_unrecognized_diagnostics(self):
        for raw in (b"", b"email;amount\n", b"email;amount\nx", b'email;amount\n"x;1'):
            with self.assertRaises((ValueError, csv.Error)):
                slides(raw)
        with patch("pilots.crm_slides.audit", return_value="record;checks\n1;unexpected\n"):
            with self.assertRaises(ValueError):
                slides(b"")


    def test_slide_layout_and_print_in_offline_chrome(self):
        import base64
        import os
        from urllib.parse import quote
        from pilots import browser_desk

        if not browser_desk.driver() and os.getenv("RUNNER_OS") != "Linux":
            self.skipTest("ChromeDriver unavailable")

        def inspect(call, element, scratch, data):
            # Fixed synthetic fixture with all action paragraphs and 500 rows.
            page = slides(b"email;amount\n" + b"x@example.test;0\n;\n" * 250)
            call("POST", "/url", {"url": "data:text/html;charset=utf-8," + quote(page)})

            def chrome(cmd, **params):
                return call("POST", "/goog/cdp/execute", {"cmd": cmd, "params": params})

            for width, height in ((375, 812), (1280, 720)):
                chrome("Emulation.setDeviceMetricsOverride", width=width, height=height,
                       deviceScaleFactor=1, mobile=False)
                layout = call("POST", "/execute/sync", {"args": [], "script": """
                    return [innerWidth, document.documentElement.scrollWidth <= document.documentElement.clientWidth,
                            document.querySelectorAll('section').length,
                            document.querySelectorAll('article').length,
                            document.querySelector('strong').innerText];
                """})
                self.assertEqual(layout, [width, True, 3, 4, "500 из 500"])
            pdf = chrome("Page.printToPDF", preferCSSPageSize=True, printBackground=True)
            content = base64.b64decode(pdf["data"])
            self.assertTrue(content.startswith(b"%PDF-"))
            self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", content)), 3)

        with patch("pilots.form_workspace.run", side_effect=inspect) as rendered:
            browser_desk._session("audit-form")
            rendered.assert_called_once()
