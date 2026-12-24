from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

from pilots.checklist_export import export, verify_editions
from pilots.crm_audit import audit


_READY = (all(find_spec(package) for package in ("docx", "reportlab", "pypdf"))
          and all(Path("/usr/share/fonts/truetype/dejavu", name).is_file()
                  for name in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")))
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class ChecklistInput(unittest.TestCase):
    def test_reject_invalid_revision_or_report_before_rendering(self):
        for revision in (True, 0, -1, 1000000, "1", 2.0):
            with self.subTest(revision=revision), self.assertRaises(ValueError):
                export("record;checks\n1;ok", revision=revision)
        for report in ("email;amount\nuser@example.test;4", "record;checks\n1;other",
                       "record;checks\n1;email_repeated", "record;checks\n1;ok\n3;ok",
                       "record;checks\n1;ok;secret", b"record;checks\n1;ok"):
            with self.subTest(report=report), self.assertRaises(ValueError):
                export(report, revision=1)


@unittest.skipUnless(_READY, "Needs python-docx, ReportLab, pypdf and DejaVu Sans")
class ChecklistReadback(unittest.TestCase):
    @staticmethod
    def repack(parts):
        out = BytesIO()
        with ZipFile(out, "w", compression=ZIP_DEFLATED) as archive:
            for key, data in parts.items():
                archive.writestr(key, data)
        return out.getvalue()

    def test_reopen_complete_bounded_word_package_before_delivery(self):
        report = "record;checks\n1;ok\n"
        word, pdf = export(report, revision=1)
        with ZipFile(BytesIO(word)) as archive:
            parts = {name: archive.read(name) for name in archive.namelist()}
        key = "word/document.xml"
        broken = {
            "only main XML": {key: parts[key]},
            "missing main relationship": {
                **parts, "_rels/.rels": parts["_rels/.rels"].replace(
                    b"word/document.xml", b"word/missing.xml")},
            "excess expansion": {**parts, "extra": b"x" * 4_000_000},
        }
        for case, files in broken.items():
            with self.subTest(case=case), self.assertRaises(ValueError):
                verify_editions(report, 1, self.repack(files), pdf)

    def test_reject_extra_page_breaks_even_when_text_is_unchanged(self):
        report = audit(b"email;amount\n" + b";1\n" * 25)
        word, pdf = export(report, revision=1)
        with ZipFile(BytesIO(word)) as archive:
            parts = {name: archive.read(name) for name in archive.namelist()}
        key = "word/document.xml"
        br = b'<w:br w:type="page"/>'
        for anchor, addition in ((b"</w:t>", br), (b"1</w:t>", br), (br, br),
                                 (b"<w:pPr>", b"<w:pageBreakBefore/>")):
            with self.subTest(anchor=anchor):
                self.assertIn(anchor, parts[key])
                changed = parts[key].replace(anchor, anchor + addition, 1)
                with self.assertRaises(ValueError):
                    verify_editions(report, 1, self.repack({**parts, key: changed}), pdf)

    def test_verify_rejects_invalid_revision_even_if_labels_match(self):
        report = "record;checks\n1;ok\n"
        word, pdf = export(report, revision=1)
        for revision in (True, 0, -1, 1000000, "1", 2.0):
            with self.subTest(revision=revision), self.assertRaises(ValueError):
                verify_editions(report, revision, word, pdf)

    def word_pages(self, data):
        # Read the actual package independently of the writer, including hard breaks.
        with ZipFile(BytesIO(data)) as package:
            root = ET.fromstring(package.read("word/document.xml"))
        pages = [([], [])]
        for block in root.find(_W + "body"):
            headings, table = pages[-1]
            if block.tag == _W + "p":
                br = block.find(".//" + _W + "br")
                if br is not None:
                    self.assertEqual(br.get(_W + "type"), "page")
                    self.assertTrue(table)
                    pages.append(([], []))
                else:
                    headings.append("".join(block.itertext()))
            elif block.tag == _W + "tbl":
                self.assertFalse(table)
                for row in block.findall(_W + "tr"):
                    cells = row.findall(_W + "tc")
                    self.assertEqual([int(c.find(".//" + _W + "tcW").get(_W + "w"))
                                      for c in cells], [1520, 4400, 4160])
                    table.append(tuple("".join(c.itertext()) for c in cells))
        return pages

    def pdf_pages(self, data):
        from pypdf import PdfReader

        pages = []
        for page in PdfReader(BytesIO(data), strict=True).pages:
            lines = []

            def collect(text, cm, tm, font, size):
                if text.strip():
                    lines.append((text.strip(), round(tm[4]), round(tm[5])))

            page.extract_text(visitor_text=collect)
            table = []
            for start in range(3, len(lines), 3):
                values, x, y = zip(*lines[start:start + 3])
                self.assertEqual(x, (54, 130, 350))
                self.assertEqual(y, (702 - 25 * len(table),) * 3)
                self.assertGreater(y[0], 44)
                table.append(values)
            pages.append(([text for text, _, _ in lines[:3]], table))
        return pages

    def test_change_at_page_boundary_preserves_other_rows_and_both_editions(self):
        header = ("Запись", "Электронная почта", "Сумма")
        rows = [(str(n), "В порядке", "В порядке") for n in range(1, 27)]
        rows[0] = ("1", "Сверить повторы", "В порядке")
        rows[23] = ("24", "Заполнить адрес", "Заполнить сумму")
        rows[24] = ("25", "Проверить формат", "Проверить формат и знак")
        rows[25] = ("26", "Сверить повторы", "В порядке")
        sample = (b"email;amount\na@example.test;999999\n"
                  + b"".join(f"user{n}@example.test;5\n".encode() for n in range(2, 24))
                  + b";\nwrong;0\nA@example.test;6\n")
        first = audit(sample)
        corrected = first.replace("25;email_format|amount_invalid", "25;ok")
        original = export(first, revision=1)
        edited = export(corrected, revision=2)
        self.assertNotEqual(original[0], edited[0])
        self.assertNotEqual(original[1], edited[1])
        for version, pair, count in ((1, original, 4), (2, edited, 3)):
            if version == 2:
                rows[24] = ("25", "В порядке", "В порядке")
            summary = (f"Всего записей — 26. Требуют проверки — {count}. "
                       f"Без замечаний — {26 - count}.")
            expected = [([f"Версия {version}   /   Страница {page} из 2   /   Нумерация с 1 без заголовка",
                          "Проверка CRM перед импортом", summary], [header, *group])
                        for page, group in ((1, rows[:24]), (2, rows[24:]))]
            self.assertEqual(self.word_pages(pair[0]), expected)
            self.assertEqual(self.pdf_pages(pair[1]), expected)
        with patch("time.time", return_value=1700000000):
            self.assertEqual(export(first, revision=1), original)

    def test_full_report_has_no_extra_pages_or_lost_rows(self):
        report = audit(b"email;amount\n" + b";1\n" * 500)
        word, pdf = export(report, revision=999999)
        verify_editions(report, 999999, word, pdf)
        for pages in (self.word_pages(word), self.pdf_pages(pdf)):
            self.assertEqual(len(pages), 21)
            self.assertEqual([row for _, table in pages for row in table[1:]],
                             [(str(n), "Заполнить адрес", "В порядке") for n in range(1, 501)])
