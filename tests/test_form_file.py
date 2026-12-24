"""Offline rehearsal. No uploads to external services and no production data."""
import base64
from functools import partial
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilots import browser_desk, form_file as files
from pilots.csv_workbook import workbook


XLSX = workbook(files.SAMPLE.decode("ascii"), ("record", "checks"))
FIXTURES = ((files.NAME, files.MIME, files.SAMPLE),
            ("demo-checks.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", XLSX))


class LocalAttachment(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.sample = self.folder / files.NAME

    def test_filename_mime_size_and_content_are_bound(self):
        self.sample.write_bytes(files.SAMPLE)
        self.assertEqual(files.checked(self.folder, files.NAME, files.MIME), files.SAMPLE)
        for name in ("../" + files.NAME, str(self.sample), files.NAME + ".exe", files.NAME + "\n"):
            with self.assertRaises(ValueError):
                files.checked(self.folder, name, files.MIME)
        with self.assertRaises(ValueError):
            files.checked(self.folder, files.NAME, "text/html")
        for data in (b"", b"a" * (files.LIMIT + 1), b"<html>", files.SAMPLE.replace(b"1;", b"9;")):
            self.sample.write_bytes(data)
            with self.assertRaises(ValueError):
                files.checked(self.folder, files.NAME, files.MIME)

    def test_only_the_fixed_workbook_is_accepted(self):
        name, mime, sample = FIXTURES[1]
        target = self.folder / name
        target.write_bytes(sample)
        self.assertEqual(files.checked(self.folder, name, mime), sample)
        for wrong in ("", files.MIME, "application/zip", "application/octet-stream"):
            with self.assertRaises(ValueError):
                files.checked(self.folder, name, wrong)
        for data in (files.SAMPLE, sample[:-1], sample + b"x", sample[:-1] + b"x"):
            target.write_bytes(data)
            with self.assertRaises(ValueError):
                files.checked(self.folder, name, mime)
        self.sample.write_bytes(sample)
        for wrong in (mime, files.MIME):
            with self.assertRaises(ValueError):
                files.checked(self.folder, files.NAME, wrong)
        for wrong in ("../" + name, "other.xlsx", "demo-checks.xlsm", None):
            with self.assertRaises(ValueError):
                files.run(self.fail, self.fail, self.folder, name=wrong)
        self.assertFalse((self.folder / "preview.html").exists())

    def test_no_links_or_non_regular_files(self):
        source = self.folder / "other"
        for name, mime, sample in FIXTURES:
            source.write_bytes(sample)
            target = self.folder / name
            for create in (lambda: target.symlink_to(source),
                           lambda: os.link(source, target), lambda: os.mkfifo(target)):
                create()
                with self.assertRaises((ValueError, OSError)):
                    files.checked(self.folder, name, mime)
                target.unlink()

    def test_interruption_readback_and_replay(self):
        for name, mime, sample in FIXTURES:
            with self.subTest(name=name):
                self._exercise(name, mime, sample)

    def _exercise(self, name, mime, sample):
        href = "data:" + mime + ";base64," + base64.b64encode(sample).decode("ascii")
        for fault in ("none", "cancel", "changed", "corrupt", "occupied", "mismatch", "mime"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as root:
                folder = Path(root)
                downloaded = folder / name
                actions = []

                def call(method, path, data=None):
                    if method == "GET":
                        return {"/url": (folder / "preview.html").as_uri(),
                                "#save/property/href": href,
                                "#save/property/download": name,
                                "#preview/property/type": "file",
                                "#preview/property/accept": mime,
                                "#preview/property/value": "old" if fault == "occupied" else ""}[path]
                    if path == "/url":
                        html = (folder / "preview.html").read_text(encoding="utf-8")
                        self.assertIn(f'download="{name}" href="{href}"', html)
                        self.assertIn(f'accept="{mime}"', html)
                        return
                    actions.append(path)
                    if path == "#save/click":
                        downloaded.write_bytes(b"bad" if fault == "corrupt" else sample)
                    elif path == "#preview/value":
                        self.assertNotEqual(Path(data["text"]), downloaded)
                        downloaded.write_bytes(b"changed")
                        self.assertEqual(Path(data["text"]).read_bytes(), sample)
                    elif path == "/execute/async":
                        self.assertEqual(data["args"], [len(sample)])
                        return [name, "" if fault == "mime" else mime, len(sample),
                                [] if fault == "mismatch" else list(sample)]
                    else:
                        self.fail("Unexpected action")

                def element(selector):
                    return "changed" if fault == "changed" and actions else selector
                if fault == "none":
                    self.assertTrue(files.run(call, element, folder, name=name))
                else:
                    with self.assertRaises((InterruptedError, ValueError)):
                        files.run(call, element, folder, name=name,
                                  cancelled=lambda: fault == "cancel" and bool(actions))
                for retry, _, _ in FIXTURES:
                    with self.assertRaises(FileExistsError):
                        files.run(call, element, folder, name=retry)
                self.assertEqual(set(folder.iterdir()), {folder / "preview.html", downloaded})
                expected = ["#save/click"]
                if fault in ("none", "mismatch", "mime"):
                    expected += ["#preview/value", "/execute/async"]
                self.assertEqual(actions, expected)

    @unittest.skipUnless(browser_desk.driver() or os.getenv("RUNNER_OS") == "Linux",
                         "ChromeDriver unavailable")
    def test_local_chrome_download_and_preview(self):
        for run in (files.run, partial(files.run, name=files.XLSX_NAME)):
            with self.subTest(run=run), patch.object(browser_desk, "_test_product", run):
                self.assertTrue(browser_desk.inspect_product())
