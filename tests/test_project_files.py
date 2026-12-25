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

    def test_rotation_retires_all_handles_even_when_rights_return(self):
        self.store.create(*self.a, b"original")
        restricted = self.store.replace_grants({("bob", "alpha"): {"read"}})
        self.assertEqual(restricted.read("bob", "alpha", "rows.csv"), b"original")
        with self.assertRaises(PermissionError):
            restricted.read(*self.a)
        current = restricted.replace_grants(self.grants)
        for old in (self.store, restricted):
            with patch("os.open", side_effect=AssertionError("stale disk access")):
                with self.assertRaises(PermissionError):
                    old.read("bob", "alpha", "rows.csv")
                with self.assertRaises(PermissionError):
                    old.create(*self.b, b"stale")
                with self.assertRaises(PermissionError):
                    old.replace_grants(self.grants)
        self.assertEqual(current.read(*self.a), b"original")
        self.assertTrue(current.create(*self.b, b"fresh"))

    def test_one_successor_and_invalid_policy_does_not_install(self):
        with self.assertRaises(ValueError):
            self.store.replace_grants({("ann", "alpha"): {"send"}})
        def replace(_):
            try:
                return self.store.replace_grants({})
            except PermissionError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            successors = [s for s in pool.map(replace, range(2)) if s is not None]
        self.assertEqual(len(successors), 1)
        with self.assertRaises(PermissionError):
            successors[0].create(*self.a, b"forbidden")

    def test_revoke_at_final_check_before_publication_and_cancel(self):
        for stop in (False, True):
            with self.subTest(stop=stop):
                old = ProjectFiles(self.root, self.grants)
                current = []
                def rotate():
                    revoked = old.replace_grants({})
                    current.append(revoked.replace_grants(self.grants))
                    return stop
                answers = iter((lambda: False, rotate))
                with self.assertRaises(CancelledError if stop else PermissionError):
                    old.create(*self.a, b"x", cancelled=lambda: next(answers)())
                self.assertFalse(list(self.alpha.iterdir()))
                self.assertTrue(current[0].create(*self.a, b"fresh"))
                (self.alpha / "rows.csv").unlink()

    def test_retired_during_first_probe_does_not_open_project(self):
        def probe():
            self.store.replace_grants({})
            return False
        with patch("os.open", side_effect=AssertionError("stale disk access")):
            with self.assertRaises(PermissionError):
                self.store.create(*self.a, b"x", cancelled=probe)

    def test_revoke_while_read_in_progress_withholds_result(self):
        from pilots import project_files
        read = project_files._read
        self.store.create(*self.a, b"sample")
        def delayed(*args):
            data = read(*args)
            self.store.replace_grants({})
            return data
        with patch.object(project_files, "_read", side_effect=delayed):
            with self.assertRaises(PermissionError):
                self.store.read(*self.a)

    def test_retry_with_new_grants_after_publication_and_lost_ack(self):
        current = []
        def fail(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                current.append(self.store.replace_grants({}))
                raise OSError("No receipt")
        with patch("os.fsync", side_effect=fail), self.assertRaises(OSError):
            self.store.create(*self.a, b"complete")
        for old in (self.store, current[0]):
            with self.assertRaises(PermissionError):
                old.create(*self.a, b"complete")
        fresh = current[0].replace_grants(self.grants)
        self.assertFalse(fresh.create(*self.a, b"complete"))
        self.assertEqual(fresh.read(*self.a), b"complete")
        self.assertEqual(len(list(self.alpha.iterdir())), 1)

    def test_hold_read_excludes_rotation_during_short_receipt(self):
        from threading import Event
        started = Event()
        def revoke():
            started.set()
            return self.store.replace_grants({})
        self.store.create(*self.a, b"input")
        with self.assertRaises(PermissionError), self.store.hold_read("inbox", "alpha", "rows.csv"):
            self.fail("Create-only actor held a read grant")
        with ThreadPoolExecutor(max_workers=1) as pool:
            with self.store.hold_read(*self.a):
                future = pool.submit(revoke)
                self.assertTrue(started.wait(timeout=5))
                with self.assertRaises(TimeoutError):
                    future.result(timeout=0.05)
            revoked = future.result(timeout=5)
        for old in (self.store, revoked):
            with self.assertRaises(PermissionError), old.hold_read(*self.a):
                self.fail("Inactive grant")

    def test_revoke_during_table_job_keeps_only_input_until_authorized_retry(self):
        from pilots.project_table import check_table
        data = b"email;amount\na@example.test;1\n"
        self.store.create(*self.a, data)
        defaults = dict(headers=("email", "amount"), email="email", amount="amount")
        current = []
        def rotate():
            current.append(self.store.replace_grants(self.grants))
            return False
        checks = iter((lambda: False, lambda: False, rotate))
        with self.assertRaises(PermissionError):
            check_table(self.store, *self.a, cancelled=lambda: next(checks)(), **defaults)
        self.assertEqual(list(self.alpha.iterdir()), [self.alpha / "rows.csv"])
        self.assertEqual(current[0].read(*self.a), data)
        self.assertTrue(check_table(current[0], *self.a, **defaults)["created"])
        self.assertFalse(check_table(current[0], *self.a, **defaults)["created"])
