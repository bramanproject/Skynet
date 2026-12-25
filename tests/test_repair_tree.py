from concurrent.futures import CancelledError
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import unittest

from pilots.integer_repair import propose

SOURCE = '''def reserve(units):
    if not isinstance(units, int) or 0 >= units:
        raise ValueError("units must be a positive integer.")
    return units
'''
PATH = "pilots/reserve.py"


class RepairTree(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root).decode().strip()

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git("init", "-q")
        for package in ("pilots", "skynet_runtime"):
            (self.root / package).mkdir()
        (self.root / PATH).write_text(SOURCE)
        (self.root / "skynet_runtime/unit.py").write_text(SOURCE.replace("0 >= units", "not units > 0"))
        (self.root / "keep").write_text("untouched")
        self.git("add", ".")
        self.base = self.git("write-tree")

    def test_reversed(self):
        self.assertTrue(propose(PATH, SOURCE).findings)

    def test_tree_application(self):
        from pilots.repair_tree import stage
        (self.root / "keep").write_text("pending user edits")
        result = stage(self.root, self.base)
        self.assertEqual(result.count, 2)
        self.assertEqual(self.git("show", result.tree + ":" + PATH),
                         SOURCE.replace("if ", "if isinstance(units, bool) or ").strip())
        self.assertEqual(self.git("show", result.tree + ":keep"), "untouched")
        self.assertEqual(self.git("write-tree"), self.base)
        self.assertEqual((self.root / PATH).read_text(), SOURCE)
        self.assertEqual((self.root / "keep").read_text(), "pending user edits")
        self.assertEqual(stage(self.root, self.base), result)
        clean = stage(self.root, result.tree)
        self.assertEqual((clean.tree, clean.count), (result.tree, 0))

    def test_refuse_unrelated_edits_and_shadowing(self):
        from pilots.repair_tree import _inspect
        fixed = SOURCE.replace("if ", "if isinstance(units, bool) or ")
        for wrong in (fixed.replace("return units", "return 1"),
                      fixed.replace("units, bool", "other, bool"),
                      fixed.replace("0 >=", "1 >=")):
            with self.assertRaises(ValueError):
                _inspect(SOURCE, wrong, 1)
        with self.assertRaises(ValueError):
            propose(PATH, "try: pass\nexcept Exception as bool: pass\n" + SOURCE)

    def test_cancel_preserves_index(self):
        from pilots.repair_tree import stage
        with self.assertRaises(CancelledError):
            stage(self.root, self.base, cancelled=lambda: True)
        self.assertEqual(self.git("write-tree"), self.base)
        with self.assertRaises(ValueError):
            stage(self.root, "HEAD")

    def prepare(self):
        from pilots.review_pair import ReviewPlan
        self.sha = self.git("-c", "user.name=offline", "-c", "user.email=test@example.test",
                            "commit-tree", self.base, "-m", "fixture")
        self.db = sqlite3.connect(self.root / "review.db")
        self.addCleanup(self.db.close)
        self.args = (self.root, self.db, self.sha, lambda: self.sha,
                     ReviewPlan(1, 2, 0, 0), {1: "writer", 2: "critic"})

    def test_blind_recovery(self):
        from pilots.repair_tree import review
        self.prepare()
        packets = []
        def interrupted(packet):
            packets.append(packet)
            raise TimeoutError()
        result, receipt, agreed = review(*self.args, send=interrupted)
        self.assertFalse(agreed)
        self.assertEqual(receipt["status"], "pending")
        packet, = packets
        self.assertNotIn("units", str(packet))
        self.assertNotIn("reserve", str(packet))
        reply = {"id": packet["id"], "results": {
            label: dict(verdict="pass" if "bool" in value else "fail",
                        reason="Inspect boolean guard", example="Try the value True")
            for label, value in packet["artifacts"].items()}}
        self.db.close()
        with sqlite3.connect(self.root / "review.db") as reopened:
            self.addCleanup(reopened.close)
            args = (self.root, reopened, *self.args[2:])
            recovered, _, agreed = review(*args, send=interrupted, recover=packet["id"],
                                          lookup=lambda uid: ("critic", reply))
            self.assertTrue(agreed)
            self.assertEqual(result, recovered)
            self.assertTrue(review(*args, send=interrupted)[2])
            self.assertEqual(len(packets), 1)

    def test_stale_during_send(self):
        from pilots.repair_tree import review
        self.prepare()
        def move(packet):
            self.sha = "f"*40
        with self.assertRaisesRegex(ValueError, "Stale"):
            review(*self.args, send=move)

    def test_disagreement_does_not_pass(self):
        from pilots.repair_tree import review
        self.prepare()
        def approve_both(packet):
            return "critic", dict(id=packet["id"], results={
                key: dict(verdict="pass", reason="Uncritical acceptance", example="One is valid")
                for key in packet["artifacts"]})
        self.assertFalse(review(*self.args, send=approve_both)[2])

    def test_failure_triggers_staging_only_on_matching_checkout(self):
        from pilots.repair_tree import on_failure, stage
        self.prepare()
        self.git("update-ref", "HEAD", self.sha)
        self.assertIn(stage(self.root, self.base).tree, on_failure(self.root))
        (self.root / PATH).write_text(SOURCE + "# new edit\n")
        self.assertEqual(on_failure(self.root), "Working copy changed")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.sha)

    def test_boundaries(self):
        from pilots.repair_tree import _inspect
        capped = SOURCE.replace("0 >= units", "not 1 <= units <= 123")
        fixed = capped.replace("if ", "if isinstance(units, bool) or ")
        self.assertEqual(len(_inspect(capped, fixed, 1)), 1)


class Integration(unittest.TestCase):
    git = RepairTree.git
    def setUp(self):
        from pilots.dev_integration import Snapshot, JOBS, REPO
        RepairTree.setUp(self)
        RepairTree.prepare(self)
        from pilots.repair_tree import stage
        self.staged = stage(self.root, self.base)
        self.git("update-ref", "refs/heads/dev", self.sha)
        head = self.commit(self.staged.tree)
        self.facts = Snapshot(REPO, "dev", self.sha, head, 5, 9, head, JOBS, 0, True)
        self.journal = sqlite3.connect(self.root / "merge.sqlite")
        self.addCleanup(self.journal.close)
        self.writes = []

    def commit(self, tree):
        self.commit_sha = self.git("-c", "user.name=fixture", "-c", "user.email=test@example.test",
                                   "commit-tree", tree, "-p", self.sha, "-m", "repair")
        return self.commit_sha

    def apply(self, send=None, merge=None):
        from pilots.dev_integration import integrate
        def fake(p):
            return "deepseek-flash", dict(id=p["id"], results={
                k: dict(verdict="pass" if "bool" in v else "fail",
                        reason="Check True handling", example="True must be rejected")
                for k,v in p["artifacts"].items()})
        return integrate(self.root, self.journal, self.db, snapshot=lambda:self.facts,
                         send=send or fake, merge=merge or self.writes.append)

    def test_isolated_dev(self):
        def local(s):
            self.git("update-ref", "refs/heads/dev", s.head, s.base)
            return s.head
        self.assertEqual(self.apply(merge=local), "verify-merge")
        self.assertEqual(self.git("rev-parse", "dev^{tree}"), self.staged.tree)
        self.assertEqual(self.apply(), "reconcile")
        self.assertFalse(self.writes)

    def test_conflict_and_checks(self):
        from dataclasses import replace
        start = self.facts
        for changes in (dict(target="main"), dict(skipped=1), dict(ready=False),
                        dict(passed=frozenset()), dict(run=True), dict(tested=self.sha)):
            self.facts = replace(start, **changes)
            with self.assertRaises(ValueError):
                self.apply()
        self.facts = start
        def move(p):
            self.facts = replace(start, run=10)
        with self.assertRaises(ValueError):
            self.apply(send=move)
        self.assertFalse(self.writes)

    def test_extra_file_rejected(self):
        from dataclasses import replace
        (self.root/"extra").write_text("unrelated")
        self.git("read-tree", self.staged.tree)
        self.git("add","extra")
        sha = self.commit(self.git("write-tree"))
        self.facts = replace(self.facts, head=sha, tested=sha)
        with self.assertRaisesRegex(ValueError, "rebuilt"):
            self.apply()
        self.assertFalse(self.writes)

    def test_review_timeout(self):
        self.assertEqual(self.apply(send=lambda p:None), "pending")
        self.assertEqual(self.apply(), "pending")
        self.assertFalse(self.writes)

    def test_unknown_merge_never_repeats(self):
        self.assertEqual(self.apply(), "reconcile")
        self.assertEqual(self.apply(), "reconcile")
        self.assertEqual(len(self.writes), 1)
