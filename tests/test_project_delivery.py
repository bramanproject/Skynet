"""One synthetic source, one verified result. No external connections."""
from concurrent.futures import CancelledError
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from pilots.project_files import ProjectFiles
from pilots.project_table import check_table
from test_excel_input import pack
from test_checklist_export import _READY

MAPPING = dict(headers=("Адрес", "Код", "Итого"), email="Адрес", amount="Итого")
FLAGS = ("record;checks\n1;email_repeated\n2;amount_invalid|email_repeated\n"
         "3;email_missing|amount_missing\n").encode()


class ProjectDelivery(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.folder = self.root / "shop"
        self.folder.mkdir(mode=0o700)
        self.grants = {("worker", "shop"): {"read", "create"}}
        self.actor = ("worker", "shop")
        self.store = ProjectFiles(self.root, self.grants)
        self.original = pack()
        self.store.create(*self.actor, "in.xlsx", self.original)

    def run_table(self, **settings):
        return check_table(self.store, *self.actor, "in.xlsx", **(MAPPING | settings))

    def test_no_implicit_sheet_or_fallback(self):
        for options in ({}, {"sheet": ""}, {"sheet": "missing"}, {"sheet": 1},
                        {"sheet": "Продажи", "amount": "other"},
                        {"sheet": "Продажи", "revision": True}):
            with self.assertRaises(ValueError):
                self.run_table(**options)
        self.assertEqual(list(self.folder.iterdir()), [self.folder/"in.xlsx"])
        read = self.run_table(sheet="Продажи")
        self.assertTrue(read["created"])
        self.assertNotIn("Продажи", read["output"])
        self.assertEqual(self.store.read(*self.actor, read["output"]), FLAGS)

    def test_no_output_if_cancelled_or_renderer_fails(self):
        for signal in (None, 0, True):
            with self.assertRaises(CancelledError):
                self.run_table(sheet="Продажи", revision=1, cancelled=lambda: signal)
        with patch("pilots.checklist_export.export", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                self.run_table(sheet="Продажи", revision=1)
        self.assertEqual(list(self.folder.iterdir()), [self.folder/"in.xlsx"])

    @unittest.skipUnless(_READY, "Document renderer unavailable")
    def test_bundle_and_restart_after_missing_ack(self):
        with self.assertRaises(CancelledError):
            self.run_table(sheet="Продажи", revision=1,
                           cancelled=iter([False, False, False, True]).__next__)
        self.assertEqual(list(self.folder.iterdir()), [self.folder/"in.xlsx"])
        with patch("os.fsync", side_effect=[None, OSError("lost acknowledgement")]):
            with self.assertRaises(OSError):
                self.run_table(sheet="Продажи", revision=1)
        self.store = ProjectFiles(self.root, self.grants)
        verified = self.run_table(sheet="Продажи", revision=1)
        self.assertFalse(verified["created"])
        self.assertEqual(verified["records"], 3)
        self.assertEqual(self.store.read(*self.actor, "in.xlsx"), self.original)
        with ZipFile(BytesIO(self.store.read(*self.actor, verified["output"]))) as docs:
            self.assertEqual(docs.namelist(), ["checks.csv", "checklist.docx", "checklist.pdf"])
            self.assertEqual(docs.read("checks.csv"), FLAGS)
            self.assertTrue(docs.read("checklist.pdf").startswith(b"%PDF-"))
            with ZipFile(BytesIO(docs.read("checklist.docx"))) as word:
                xml = word.read("word/document.xml").decode()
                self.assertIn("Сверить повторы", xml)
                self.assertNotIn("example.test", xml)
                self.assertNotIn("Private", xml)
        other = self.run_table(sheet="Продажи", revision=2)
        self.assertTrue(other["created"])
        self.assertNotEqual(verified["output"], other["output"])
        self.assertEqual(len(list(self.folder.iterdir())), 3)

    @unittest.skipUnless(_READY, "Document renderer unavailable")
    def test_empty_or_wrong_editions_do_not_reserve_output(self):
        from pilots.checklist_export import export
        word, pdf = export(FLAGS.decode(), revision=1)
        wrong_word, wrong_pdf = export("record;checks\n1;ok\n", revision=1)
        for pair in ((b"", b""), (wrong_word, pdf), (word, wrong_pdf)):
            with patch("pilots.checklist_export.export", return_value=pair):
                with self.assertRaises(ValueError):
                    self.run_table(sheet="Продажи", revision=1)
            self.assertEqual(list(self.folder.iterdir()), [self.folder/"in.xlsx"])
        self.assertTrue(self.run_table(sheet="Продажи", revision=1)["created"])
