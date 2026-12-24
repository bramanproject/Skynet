from concurrent.futures import CancelledError
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from pilots.repair_scan import scan
from test_repair_transfer import DONOR, PRIOR, FIXED, TARGET, TEST, WRITER


class GitTransfer(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=offline", "-c", "user.email=test@example.test",
             "-c", "commit.gpgsign=false", *args], cwd=self.root, text=True).strip()

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "-q")
        for name, source in {DONOR: PRIOR, TARGET: WRITER, TEST: "from pilots import extra"}.items():
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(source, encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "before")
        self.before = self.git("rev-parse", "HEAD")
        (self.root / DONOR).write_text(FIXED, encoding="utf-8")
        self.git("commit", "-qam", "change")
        self.after = self.git("rev-parse", "HEAD")

    def test_exact_snapshot_in_dirty_checkout_and_restart(self):
        (self.root / TARGET).write_text("unsaved work", encoding="utf-8")
        expected = self.git("status", "--porcelain")
        result = scan(self.root, self.after)
        self.assertEqual(result["parent"], self.before)
        self.assertEqual(result["source"], DONOR)
        self.assertEqual(result["files"], 3)
        suggestion, = result["proposals"]
        self.assertEqual(suggestion["path"], TARGET)
        self.assertEqual(suggestion["tests"], (TEST,))
        self.assertEqual(suggestion["functions"], ("close",))
        self.assertEqual(scan(self.root, self.after), result)
        self.assertEqual((self.root / TARGET).read_text(), "unsaved work")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.after)
        self.assertEqual(self.git("status", "--porcelain"), expected)

    def test_cancel_and_reject_unknown_bases_or_multiple_sources(self):
        with self.assertRaises(CancelledError):
            scan(self.root, self.after, cancelled=lambda: True)
        for ref in ("HEAD", "--help", "0"*40, self.before, self.git("rev-parse", "HEAD^{tree}")):
            with self.assertRaises(ValueError):
                scan(self.root, ref)
        for name in (DONOR, TARGET):
            with (self.root / name).open("a") as f:
                f.write("\n")
        self.git("commit", "-qam", "ambiguous")
        with self.assertRaises(ValueError):
            scan(self.root, self.git("rev-parse", "HEAD"))

    def test_symlink_cannot_introduce_a_source(self):
        (self.root / "pilots/linked.py").symlink_to("../unrelated")
        self.git("add", ".")
        self.git("commit", "-qm", "link")
        with self.assertRaisesRegex(ValueError, "ordinary"):
            scan(self.root, self.git("rev-parse", "HEAD"))
