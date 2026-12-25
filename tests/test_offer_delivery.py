"""One project, two pinned inputs and one verified local draft, with no dispatch."""
from concurrent.futures import CancelledError
from dataclasses import replace
from io import BytesIO
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from pilots.offer_delivery import Brief, prepare, snapshot
from pilots.project_files import ProjectFiles
from test_checklist_export import _READY
from test_excel_input import pack

TABLE = ("Код;Итого;Адрес\n001;1,25;one@example.test\n"
         "002;-2;ONE@example.test\n003;;\n004;5;two@example.test\n").encode()
QUOTE = dict(currency="RUB", base=30000, rate=1255, records=4, total=35020,
             hours=12, revisions=2, revision=1)
REFERENCE = (b"record;checks\n1;email_repeated\n2;amount_invalid|email_repeated\n"
             b"3;email_missing|amount_missing\n4;ok\n")


class SourcePair(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.folder = self.root / "demo"
        self.folder.mkdir(mode=0o700)
        self.grants = {("editor", "demo"): {"create", "read"}}
        self.store = ProjectFiles(self.root, self.grants)
        self.ctx = (self.store, "editor", "demo")
        self.brief = Brief("sample.csv", "terms.json", ("Итого", "Адрес", "Код"),
                           "Адрес", "Итого", 35020, 12, 2, 1)
        self.put("sample.csv", TABLE)
        self.put("terms.json", json.dumps(QUOTE).encode())
        self.pin = snapshot(*self.ctx, self.brief)

    def put(self, name, value):
        self.store.create("editor", "demo", name, value)

    def test_terms_and_schema_do_not_authorize_substitutions(self):
        self.put("other.json", json.dumps(dict(QUOTE, hours=10)).encode())
        self.put("new.csv", TABLE.replace(b"001", b"011"))
        for field, value in (("quote", "other.json"), ("table", "new.csv"),
                             ("amount", "Код"), ("max_hours", 11), ("max_total", 45000),
                             ("min_revisions", 1), ("revision", 2)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                prepare(*self.ctx, replace(self.brief, **{field: value}), self.pin)
        with self.assertRaises(PermissionError):
            prepare(self.store, "visitor", "demo", self.brief, self.pin)
        self.assertFalse(list(self.folder.glob("*.zip")))

    def test_bad_quotes_and_late_cancellation_leave_no_output(self):
        invalid = [dict(currency="USD"), dict(hours=13), dict(revisions=1), dict(revision=2),
                   dict(total=35019), dict(rate=1256, total=35024), dict(base=-1),
                   dict(records=3, total=33765), dict(revision=True), dict(base=30000.0),
                   dict(hours=0), dict(revisions=10), dict(send=True)]
        payloads = [json.dumps(QUOTE | changes).encode() for changes in invalid]
        payloads.extend([b'{"rate":0,' + json.dumps(QUOTE).encode()[1:], b'{}', b'[1]', b'\xff',
                         b'[' * 1100 + b']' * 1100])
        for i, raw in enumerate(payloads):
            brief = replace(self.brief, quote=f"q{i}.json")
            self.put(brief.quote, raw)
            with self.subTest(i=i), self.assertRaises(ValueError):
                prepare(*self.ctx, brief, snapshot(*self.ctx, brief))
        for signal in (True, None, 0):
            with self.assertRaises(CancelledError):
                prepare(*self.ctx, self.brief, self.pin, cancelled=lambda: signal)
        self.assertFalse(list(self.folder.glob("*.zip")))

    def test_reject_bool_and_coercion_in_controller_brief(self):
        for k, v in (("revision", True), ("max_total", "35020"), ("min_revisions", 0.0),
                     ("headers", list(self.brief.headers)), ("max_hours", 0)):
            with self.subTest(field=k), self.assertRaises(ValueError):
                snapshot(*self.ctx, replace(self.brief, **{k: v}))

    @unittest.skipUnless(_READY, "Offline document tools unavailable")
    def test_two_sources_checked_against_an_independent_reference_and_restart(self):
        result = prepare(*self.ctx, self.brief, self.pin)
        self.assertEqual((result["records"], result["flagged"], result["total"]), (4, 3, 35020))
        self.assertTrue(result["created"])
        output = self.store.read("editor", "demo", result["output"])
        from hashlib import sha256
        draft = result["draft"]
        self.assertEqual(draft.attachment, sha256(output).hexdigest())
        self.assertIn("350,20 ₽", draft.text)
        self.assertIn("дублей", draft.text)
        self.assertNotIn("example.test", draft.text)
        from pilots.offer_review import ReviewQueue
        import sqlite3
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        queue = ReviewQueue(db)
        ticket = "e" * 64
        edition = queue.stage(ticket, draft)
        queue.simulate(ticket, edition, draft, "accept")
        changed = replace(draft, text=draft.text + " Другие условия.")
        new = queue.stage(ticket, changed, previous=edition)
        self.assertEqual(queue.status(ticket, new, changed), "pending")
        with self.assertRaises(ValueError):
            queue.simulate(ticket, edition, draft, "accept")
        with ZipFile(BytesIO(output)) as archive:
            self.assertEqual(archive.namelist(), ["checks.csv", "checklist.docx",
                                                 "checklist.pdf", "offer.pdf"])
            self.assertEqual(archive.read("checks.csv"), REFERENCE)
            from pypdf import PdfReader
            pages = PdfReader(BytesIO(archive.read("offer.pdf"))).pages
            text = "\n".join(p.extract_text() for p in pages)
            self.assertEqual(len(pages), 3)
            self.assertIn("350,20", text)
            self.assertNotIn("example.test", text)
            self.assertNotIn("sample.csv", text)
        again = prepare(ProjectFiles(self.root, self.grants), "editor", "demo",
                        self.brief, self.pin)
        self.assertEqual(again, result | {"created": False})
        self.assertEqual(len(list(self.folder.iterdir())), 3)
        self.assertEqual((self.folder / "sample.csv").read_bytes(), TABLE)
        self.assertEqual((self.folder / "terms.json").read_bytes(), json.dumps(QUOTE).encode())

    @unittest.skipUnless(_READY, "Offline document tools unavailable")
    def test_selected_sheet_wrong_price_and_cancellation(self):
        original = pack()
        self.put("sample.xlsx", original)
        self.put("new.json", json.dumps(QUOTE | dict(records=3, total=33765)).encode())
        b = replace(self.brief, table="sample.xlsx", quote="new.json", sheet="Продажи")
        pin = snapshot(*self.ctx, b)
        from pilots.offer_deck import export_offer
        def change(**kw):
            return export_offer(**(kw | dict(rate=kw["rate"] - 1)))
        with patch("pilots.offer_deck.export_offer", side_effect=change), self.assertRaises(ValueError):
            prepare(*self.ctx, b, pin)
        cancelled = False
        def cancel(**kw):
            nonlocal cancelled
            result = export_offer(**kw)
            cancelled = True
            return result
        with patch("pilots.offer_deck.export_offer", side_effect=cancel), self.assertRaises(CancelledError):
            prepare(*self.ctx, b, pin, cancelled=lambda: cancelled)
        self.assertFalse(list(self.folder.glob("*.zip")))
        outcome = prepare(*self.ctx, b, pin)
        self.assertEqual((outcome["flagged"], outcome["total"]), (3, 33765))
        self.assertEqual((self.folder / "sample.xlsx").read_bytes(), original)

    @unittest.skipUnless(_READY, "Offline document tools unavailable")
    def test_recheck_input_before_publish_and_recover_missing_ack(self):
        original = self.store.read
        def swap(actor, project, name):
            nonlocal reads
            if name == "terms.json":
                reads += 1
                if reads == 2:
                    return json.dumps(QUOTE | dict(hours=10)).encode()
            return original(actor, project, name)
        reads = 0
        with patch.object(self.store, "read", side_effect=swap), self.assertRaises(ValueError):
            prepare(*self.ctx, self.brief, self.pin)
        self.assertFalse(list(self.folder.glob("*.zip")))
        def unavailable(actor, project, name):
            if name.endswith(".zip"):
                raise OSError("Lost response")
            return original(actor, project, name)
        with patch.object(self.store, "read", side_effect=unavailable), self.assertRaises(OSError):
            prepare(*self.ctx, self.brief, self.pin)
        again = prepare(*self.ctx, self.brief, self.pin)
        self.assertFalse(again["created"])
        self.assertEqual(len(list(self.folder.glob("*.zip"))), 1)

    @unittest.skipUnless(_READY and find_spec("pypdfium2"),
                         "Preview tools unavailable")
    def test_cover_selection_in_scope_and_verified_bundle(self):
        brief = replace(self.brief, covers=(1280, 1920))
        with self.assertRaises(ValueError):
            prepare(*self.ctx, brief, self.pin)
        pin = snapshot(*self.ctx, brief)
        result = prepare(*self.ctx, brief, pin)
        with ZipFile(self.folder / result["output"]) as archive:
            self.assertEqual(archive.namelist()[-2:], ["cover-1280x720.png", "cover-1920x1080.png"])
            self.assertEqual(archive.read("checks.csv"), REFERENCE)
            self.assertIsNone(archive.testzip())
        self.assertFalse(prepare(*self.ctx, brief, pin)["created"])

    @unittest.skipUnless(_READY and find_spec("pypdfium2"), "Preview tools unavailable")
    def test_complete_example_from_fresh_disposable_workspace(self):
        from pilots.offer_sample import sample
        with ZipFile(BytesIO(sample())) as bundle:
            self.assertEqual(len(bundle.namelist()), 7)
            self.assertIsNone(bundle.testzip())
            flagged = [s for s in bundle.read("checks.csv").decode().splitlines()[1:]
                       if not s.endswith(";ok")]
            self.assertEqual(flagged, [
                "2;email_repeated", "5;email_format", "7;amount_invalid|email_repeated",
                "9;email_missing", "12;amount_missing", "24;email_repeated",
                "25;amount_invalid|email_repeated"])

    @unittest.skipUnless(_READY, "Offline document tools unavailable")
    def test_worker_exit_on_either_side_of_publication(self):
        import subprocess
        import sys
        # Stop a disposable child without running Python cleanup handlers.
        worker = """
import os, sys
from pathlib import Path
from unittest.mock import patch
from pilots.offer_delivery import Brief, prepare
from pilots.project_files import ProjectFiles

root, pin, boundary = sys.argv[1:]
store = ProjectFiles(Path(root), {("editor", "demo"): {"read", "create"}})
brief = Brief("sample.csv", "terms.json", ("Итого", "Адрес", "Код"),
              "Адрес", "Итого", 35020, 12, 2, 1)
link = os.link
def interrupt(*args, **kwargs):
    if boundary == "after":
        link(*args, **kwargs)
    os._exit(43)
with patch("pilots.project_files.os.link", side_effect=interrupt):
    prepare(store, "editor", "demo", brief, pin)
"""
        for boundary, count in (("before", 2), ("after", 3)):
            task = subprocess.run([sys.executable, "-B", "-c", worker,
                                   str(self.root), self.pin, boundary],
                                  cwd=Path(__file__).resolve().parents[1], timeout=30)
            self.assertEqual(task.returncode, 43)
            self.assertEqual(len(list(self.folder.iterdir())), count)
        again = prepare(*self.ctx, self.brief, self.pin)
        self.assertFalse(again["created"])
        with ZipFile(self.folder / again["output"]) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(archive.read("checks.csv"), REFERENCE)
        self.assertEqual((self.folder / "sample.csv").read_bytes(), TABLE)
        self.assertEqual((self.folder / "terms.json").read_bytes(), json.dumps(QUOTE).encode())
