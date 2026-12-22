from io import BytesIO
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from pilots.crm_audit import audit
from pilots.crm_document import document


def paragraphs(data):
    with ZipFile(BytesIO(data)) as package:
        parts = {k: ET.fromstring(package.read(k)) for k in package.namelist()}
    return ["".join(p.itertext()) for p in parts["word/document.xml"].findall(".//{*}p")]


class Document(unittest.TestCase):
    def test_multiple_flags_one_row_and_no_original_fields(self):
        raw = b"email;amount\na@example.test;\nA@example.test;987654\nwrong;0\nb@example.test;7"
        output = document(audit(raw))
        lines = paragraphs(output)
        self.assertIn("Всего строк — 4. Требуют проверки — 3. Без замечаний — 1.", lines)
        self.assertIn("1, 2", lines)
        self.assertIn("3", lines)
        self.assertEqual(lines.count("3"), 2)
        with ZipFile(BytesIO(output)) as package:
            self.assertEqual(len(package.namelist()), 3)
            for path in package.namelist():
                content = package.read(path)
                for marker in (b"example.test", b"987654", b"wrong", b"TargetMode", b"INCLUDETEXT"):
                    self.assertNotIn(marker, content)

    def test_clean_report(self):
        report = audit(b"email;amount\nx@example.test;12")
        text = paragraphs(document(report))
        self.assertIn("Всего строк — 1. Требуют проверки — 0. Без замечаний — 1.", text)
        self.assertFalse(any("повтор" in s.lower() for s in text))
        self.assertEqual(document(report), document(report))

    def test_reject_raw_fields_missing_rows_and_invalid_combinations(self):
        for body in ("", "1;a@example.test", "1;ok|email_format", "1;ok\n3;ok",
                     "1;amount_missing|amount_invalid", "1;email_missing|email_repeated",
                     "1;email_format|email_format", "1;email_repeated", "1;ok;extra",
                     "1;ok\n1;ok", "1;<tag>", "1;ok\n2;email_repeated|email_format"):
            with self.subTest(body=body), self.assertRaises(ValueError):
                document("record;checks\n" + body + "\n")
        with self.assertRaises(ValueError):
            document("email;amount\na@example.test;3\n")

    def test_last_row_is_present(self):
        report = audit(b"email;amount\n" + b";5\n" * 500)
        self.assertTrue(any(line.endswith("499, 500") for line in paragraphs(document(report))))
