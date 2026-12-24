"""Offline rehearsal. No uploads to external services and no production data."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilots import browser_desk, form_file as files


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

    def test_no_links_or_non_regular_files(self):
        source = self.folder / "other"
        source.write_bytes(files.SAMPLE)
        for create in (lambda: self.sample.symlink_to(source),
                       lambda: os.link(source, self.sample), lambda: os.mkfifo(self.sample)):
            create()
            with self.assertRaises((ValueError, OSError)):
                files.checked(self.folder, files.NAME, files.MIME)
            self.sample.unlink()

    def test_interruption_readback_and_replay(self):
        for fault in ("none", "cancel", "changed", "corrupt", "occupied", "mismatch"):
            with self.subTest(fault=fault), tempfile.TemporaryDirectory() as root:
                folder = Path(root)
                downloaded = folder / files.NAME
                actions = []
                def call(method, path, data=None):
                    if method == "GET":
                        return {"/url": (folder / "preview.html").as_uri(),
                                "#save/property/href": files.LINK,
                                "#save/property/download": files.NAME,
                                "#preview/property/type": "file",
                                "#preview/property/accept": files.MIME,
                                "#preview/property/value": "old" if fault == "occupied" else ""}[path]
                    if path == "/url":
                        return
                    actions.append(path)
                    if path == "#save/click":
                        downloaded.write_bytes(b"bad" if fault == "corrupt" else files.SAMPLE)
                    elif path == "#preview/value":
                        self.assertNotEqual(Path(data["text"]), downloaded)
                        downloaded.write_bytes(b"changed")
                        self.assertEqual(Path(data["text"]).read_bytes(), files.SAMPLE)
                    elif path == "/execute/async":
                        return [files.NAME, files.MIME, len(files.SAMPLE),
                                [] if fault == "mismatch" else list(files.SAMPLE)]
                    else:
                        self.fail("Unexpected action")

                def element(selector):
                    return "changed" if fault == "changed" and actions else selector
                if fault == "none":
                    self.assertTrue(files.run(call, element, folder))
                else:
                    with self.assertRaises((InterruptedError, ValueError)):
                        files.run(call, element, folder, cancelled=lambda: fault == "cancel" and bool(actions))
                with self.assertRaises(FileExistsError):
                    files.run(call, element, folder)
                expected = ["#save/click"]
                if fault in ("none", "mismatch"):
                    expected += ["#preview/value", "/execute/async"]
                self.assertEqual(actions, expected)

    @unittest.skipUnless(browser_desk.driver() or os.getenv("RUNNER_OS") == "Linux",
                         "ChromeDriver unavailable")
    def test_local_chrome_download_and_preview(self):
        with patch.object(browser_desk, "_test_product", files.run):
            self.assertTrue(browser_desk.inspect_product())
