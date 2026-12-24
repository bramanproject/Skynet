from concurrent.futures import CancelledError, ThreadPoolExecutor
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import Mock, patch

from pilots.project_files import MAX_BYTES, ProjectFiles


class ProjectFilesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.alpha = self.root / "alpha"
        self.beta = self.root / "beta"
        for folder in (self.alpha, self.beta):
            folder.mkdir(mode=0o700)
        self.grants = {
            ("ann", "alpha"): {"read", "create"},
            ("bob", "beta"): {"read", "create"},
            ("bob", "alpha"): {"read"},
            ("inbox", "alpha"): {"create"},
        }
        self.store = ProjectFiles(self.root, self.grants)
        self.a = ("ann", "alpha", "rows.csv")
        self.b = ("bob", "beta", "rows.csv")

    def test_same_name_independent_content_and_restart(self):
        first = "Заказ,7".encode()
        second = b"\x00\x01"
        self.assertTrue(self.store.create(*self.a, first))
        self.assertTrue(self.store.create(*self.b, second))
        reopened = ProjectFiles(self.root, self.grants)
        self.assertEqual(reopened.read("bob", "alpha", "rows.csv"), first)
        self.assertEqual(reopened.read(*self.b), second)
        self.assertEqual((self.alpha / "rows.csv").stat().st_mode & 0o777, 0o600)
        with self.assertRaises(PermissionError):
            ProjectFiles(self.root, {}).read(*self.a)

    def test_deny_by_default_before_disk_access(self):
        self.grants["bob", "alpha"].add("create")
        with patch("os.open", side_effect=AssertionError("unexpected disk access")):
            for actor, project in (("ann", "beta"), ("nobody", "alpha"), ("ann", "missing")):
                with self.assertRaises(PermissionError):
                    self.store.read(actor, project, "rows.csv")
                with self.assertRaises(PermissionError):
                    self.store.create(actor, project, "rows.csv", b"x")
            with self.assertRaises(PermissionError):
                self.store.create("bob", "alpha", "rows.csv", b"x")
            with self.assertRaises(PermissionError):
                self.store.read("inbox", "alpha", "rows.csv")

    def test_create_only_has_no_content_comparison(self):
        key = ("inbox", "alpha", "drop.bin")
        self.assertTrue(self.store.create(*key, b"abc"))
        for data in (b"abc", b"xyz"):
            with self.assertRaises(FileExistsError):
                self.store.create(*key, data)

    def test_reject_ambiguous_grants_and_paths(self):
        for key, rights in [(("ann", "../beta"), {"read"}), (("ann", "alpha"), "read"),
                            (("ann", "beta"), {"admin"}), ("ab", {"read"})]:
            with self.assertRaises(ValueError):
                ProjectFiles(self.root, {key: rights})
        for name in ("", ".", "..", "../beta/x", "/beta/x", r"..\beta\x",
                     "sub/x", "x\x00y", ".hidden", "x" * 128):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.store.create("ann", "alpha", name, b"x")
            with self.assertRaises(ValueError):
                self.store.read("ann", "alpha", name)
        self.assertFalse(list(self.alpha.iterdir()))

    def test_reject_link_to_other_project_on_read_and_duplicate(self):
        self.store.create(*self.b, b"private")
        target = self.beta / "rows.csv"
        alias = self.alpha / "rows.csv"
        for link in (alias.symlink_to, alias.hardlink_to):
            link(target)
            with self.assertRaises(OSError):
                self.store.read(*self.a)
            with self.assertRaises(OSError):
                self.store.create(*self.a, b"private")
            self.assertEqual(target.read_bytes(), b"private")
            alias.unlink()
        self.assertEqual(self.store.read(*self.b), b"private")

    def test_no_symlinks_in_project_or_root_components(self):
        self.store.create(*self.b, b"private")
        self.alpha.rmdir()
        self.alpha.symlink_to(self.beta)
        for store in (self.store, ProjectFiles(self.alpha, self.grants)):
            with self.assertRaises(OSError):
                store.read(*self.a)
            with self.assertRaises(OSError):
                store.create("ann", "alpha", "new", b"oops")
        self.assertFalse((self.beta / "new").exists())
        # A valid project tree below a symlinked ancestor must also fail.
        (self.beta / "nested" / "alpha").mkdir(mode=0o700, parents=True)
        (self.beta / "nested").chmod(0o700)
        store = ProjectFiles(self.alpha / "nested", self.grants)
        with self.assertRaises(OSError):
            store.create(*self.a, b"oops")

    def test_nonregular_public_and_oversize_files(self):
        path = self.alpha / "rows.csv"
        os.mkfifo(path, 0o600)
        with self.assertRaises(PermissionError):
            self.store.read(*self.a)
        path.unlink()
        with self.assertRaises(ValueError):
            self.store.create(*self.a, bytes(MAX_BYTES + 1))
        path.touch(mode=0o600)
        with path.open("wb") as stream:
            stream.truncate(MAX_BYTES + 1)
        with self.assertRaises(ValueError):
            self.store.read(*self.a)
        path.write_bytes(b"x")
        for entry in (path, self.alpha, self.root):
            previous = stat.S_IMODE(entry.stat().st_mode)
            entry.chmod(previous | 0o040)
            with self.assertRaises(PermissionError):
                self.store.read(*self.a)
            entry.chmod(previous)

    def test_two_writers_and_conflicting_retry(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: self.store.create(*self.a, b"x"), range(2)))
        self.assertCountEqual(outcomes, [True, False])
        with self.assertRaises(FileExistsError):
            self.store.create(*self.a, b"y")
        self.assertEqual(self.store.read(*self.a), b"x")

    def test_cancel_before_work_or_at_commit_and_retry(self):
        for stops in ([True], [False, True]):
            with self.assertRaises(CancelledError):
                self.store.create(*self.a, b"x", cancelled=Mock(side_effect=stops))
            self.assertFalse(list(self.alpha.iterdir()))
        self.assertTrue(self.store.create(*self.a, b"x"))

    def test_io_failure_before_and_after_publication(self):
        for effects, published in (([OSError()], False), ([None, OSError()], True)):
            with patch("os.fsync", side_effect=effects), self.assertRaises(OSError):
                self.store.create(*self.a, b"complete")
            self.assertEqual(bool(list(self.alpha.iterdir())), published)
        reopened = ProjectFiles(self.root, self.grants)
        self.assertFalse(reopened.create(*self.a, b"complete"))
        self.assertEqual(reopened.read(*self.a), b"complete")
