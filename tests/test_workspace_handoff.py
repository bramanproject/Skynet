"""Audit 45. Exercise an offline handoff using only Git fixtures created by this test."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from pilots.change_workspace import prepare


def git(root, *args, data=None, trace=None):
    # Temporary repositories must be quiescent when their directory is removed.
    return subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "-c", "user.name=fixture",
         "-c", "user.email=fixture@example.test", "-c", "maintenance.auto=false", *args],
        cwd=root, input=data, capture_output=True, text=True, timeout=10, check=True,
        env={**({"GIT_TRACE2_EVENT": str(trace)} if trace else {}),
             "PATH": "/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1",
             "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_ALLOW_PROTOCOL": ""},
    ).stdout.strip()


class WorkspaceHandoff(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.writer, self.reader = root / "writer", root / "reader"
        for repo in (self.writer, self.reader):
            repo.mkdir()
            git(repo, "init", "-b", "work")
        git(self.writer, "commit", "--allow-empty", "-m", "shared base")
        self.base = git(self.writer, "rev-parse", "HEAD")
        seed = str(root / "base.bundle")
        git(self.writer, "bundle", "create", seed, "refs/heads/work")
        git(self.reader, "bundle", "unbundle", seed)
        git(self.reader, "update-ref", "refs/heads/work", self.base, "0" * 40)

        self.spec = dict(goal="count records", inputs="sample", output="count",
                         acceptance="two records", rollback="discard copy")
        self.task = prepare(self.writer, "work", self.base, 45, self.spec)
        self.ref = "refs/heads/" + self.task
        git(self.writer, "switch", self.task)
        (self.writer / "count.txt").write_bytes(b"2\n")
        git(self.writer, "add", "count.txt")
        git(self.writer, "commit", "-m", "count fixture")
        self.tip = git(self.writer, "rev-parse", "HEAD")
        self.bundle = str(root / "change.bundle")
        git(self.writer, "bundle", "create", self.bundle, self.ref, "^" + self.base)

    def stage(self, expected):
        # The bundle carries objects, never the decision to move a local ref.
        git(self.reader, "bundle", "verify", self.bundle)
        advertised = git(self.reader, "bundle", "list-heads", self.bundle)
        if advertised != f"{expected} {self.ref}":
            raise ValueError("Unexpected handoff")
        name = prepare(self.reader, "work", self.base, 45, self.spec)
        self.assertEqual(name, self.task)
        git(self.reader, "bundle", "unbundle", self.bundle)
        self.assertEqual(git(self.reader, "rev-list", "--parents", "-1", expected),
                         f"{expected} {self.base}")

    def transfer(self, expected):
        self.stage(expected)
        self.advance(expected)

    def advance(self, expected):
        # A concurrent edit after prepare must invalidate the entire transaction.
        git(self.reader, "update-ref", "--no-deref", "--stdin",
            data=f"verify refs/heads/work {self.base}\nupdate {self.ref} {expected} {self.base}\n")

    def test_exact_commit_without_checkout_or_index_change(self):
        local = self.reader / "count.txt"
        local.write_bytes(b"staged\n")
        git(self.reader, "add", "count.txt")
        local.write_bytes(b"unfinished\n")
        before = git(self.reader, "status", "--porcelain")
        with self.assertRaises(subprocess.CalledProcessError):
            git(self.reader, "cat-file", "-e", self.tip)
        self.transfer(self.tip)
        self.assertEqual(git(self.reader, "rev-parse", self.ref), self.tip)
        self.assertEqual(git(self.reader, "show", self.ref + ":count.txt"), "2")
        self.assertEqual(git(self.reader, "branch", "--show-current"), "work")
        self.assertEqual(git(self.reader, "rev-parse", "HEAD"), self.base)
        self.assertEqual(git(self.reader, "show", ":count.txt"), "staged")
        self.assertEqual(local.read_bytes(), b"unfinished\n")
        self.assertEqual(git(self.reader, "status", "--porcelain"), before)
        self.assertEqual(git(self.reader, "remote"), "")
        with self.assertRaises(ValueError):
            self.transfer(self.tip)
        self.assertEqual(git(self.reader, "rev-parse", self.ref), self.tip)

    def test_wrong_expected_commit_or_moved_base_creates_no_task(self):
        with self.assertRaisesRegex(ValueError, "Unexpected handoff"):
            self.transfer(self.base)
        self.assertFalse(git(self.reader, "branch", "--list", "audit/*"))
        git(self.reader, "commit", "--allow-empty", "-m", "new base")
        current = git(self.reader, "rev-parse", "HEAD")
        with self.assertRaises(ValueError):
            self.transfer(self.tip)
        self.assertEqual(git(self.reader, "rev-parse", "HEAD"), current)
        self.assertFalse(git(self.reader, "branch", "--list", "audit/*"))

    def test_existing_task_preserves_independent_commit(self):
        prepare(self.reader, "work", self.base, 45, self.spec)
        git(self.reader, "switch", self.task)
        git(self.reader, "commit", "--allow-empty", "-m", "other work")
        other = git(self.reader, "rev-parse", "HEAD")
        git(self.reader, "switch", "work")
        with self.assertRaises(ValueError):
            self.transfer(self.tip)
        self.assertEqual(git(self.reader, "rev-parse", self.ref), other)
        self.assertEqual(git(self.reader, "rev-parse", "HEAD"), self.base)

    def test_fixture_commit_leaves_no_background_maintenance(self):
        log = self.reader.parent / "commit.trace"
        git(self.reader, "commit", "--allow-empty", "-m", "probe", trace=log)
        events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertTrue(any(e.get("name") == "commit" for e in events))
        for event in events:
            if event["event"] == "child_start":
                self.assertNotIn("maintenance", event["argv"])

    def test_base_race_after_object_transfer_does_not_advance_task(self):
        self.stage(self.tip)
        git(self.reader, "commit", "--allow-empty", "-m", "parallel work")
        current = git(self.reader, "rev-parse", "HEAD")
        with self.assertRaises(subprocess.CalledProcessError):
            self.advance(self.tip)
        self.assertEqual(git(self.reader, "rev-parse", self.ref), self.base)
        self.assertEqual(git(self.reader, "rev-parse", "HEAD"), current)
