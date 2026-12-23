"""Branch migration dry run using disposable SQLite databases and synthetic jobs only."""
from contextlib import closing
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from skynet_runtime import backup, owner_plan as plan, plan_checks as checks
from skynet_runtime.store import Store


class BranchHandover(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "dry-run.sqlite3"
        self.sha = "a" * 40
        self.data = plan.checked(dict(priorities={}, reviews=[], tasks=[dict(
            id="sample", title="Проверка копии", source="chat", priority="direct",
            operation="restore-check", status="planned")]))
        self.db = Store(self.path)
        self.addCleanup(lambda: self.db.close())
        self.action = Mock(return_value="fixture")
        self.send = Mock()
        self.net = Mock(side_effect=AssertionError("offline only"))
        for p in (
            patch.dict(os.environ, RAILWAY_GIT_BRANCH="main", RAILWAY_GIT_COMMIT_SHA=self.sha,
                       SKYNET_GITHUB_TOKEN="fixture", clear=True),
            patch.object(plan, "_remote", None),
            patch.dict(checks.ACTIONS, {"restore-check": self.action}),
            patch("socket.socket.connect", self.net),
        ):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.net.assert_not_called()

    def tick(self):
        checks.tick(self.db, None, self.send)

    def remember(self):
        plan._remember(self.db, self.sha, self.data)

    def reboot(self, branch):
        self.db.close()
        os.environ["RAILWAY_GIT_BRANCH"] = branch
        plan._remote = None
        self.db = Store(self.path)
        plan.restore(self.db)

    def test_dev_and_temporary_branches_cannot_run_or_send(self):
        for branch in ("dev", "work/example", "sandbox", ""):
            with self.subTest(branch=branch), patch.dict(os.environ, RAILWAY_GIT_BRANCH=branch):
                self.remember()
                self.tick()
                self.action.assert_not_called()
                self.send.assert_not_called()

    def test_main_requires_live_route_and_exact_build(self):
        self.remember()
        for changes in (dict(SKYNET_GITHUB_TOKEN=""), dict(RAILWAY_GIT_COMMIT_SHA=""),
                        dict(RAILWAY_GIT_COMMIT_SHA="b"*40)):
            with patch.dict(os.environ, changes):
                self.tick()
                self.action.assert_not_called()
        with patch.dict(os.environ, RAILWAY_GIT_BRANCH=plan._BRANCH):
            self.remember()
        self.tick()
        self.action.assert_not_called()
        self.send.assert_not_called()
        self.remember()
        self.tick()
        self.action.assert_called_once()
        self.send.assert_called_once()

    def test_paused_live_cache_and_rollback_do_not_repeat(self):
        self.remember()
        self.db.set_paused(True)
        self.reboot("main")
        self.assertTrue(self.db.is_paused())
        self.assertTrue(plan.current().cached)
        self.tick()
        self.db.set_paused(False)
        self.tick()
        self.action.assert_not_called()
        self.remember()
        self.tick()
        for branch in (plan._BRANCH, "main"):
            self.reboot(branch)
            self.remember()
            self.tick()
        self.action.assert_called_once()
        self.send.assert_called_once()

    def test_lost_ack_and_new_branch_only_redeliver_same_receipt(self):
        self.reboot(plan._BRANCH)
        self.remember()
        self.send.side_effect = TimeoutError
        self.tick()
        original = self.send.call_args.args[0]
        self.reboot("main")
        self.remember()
        self.send.side_effect = None
        self.tick()
        self.tick()
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(original, self.send.call_args.args[0])
        self.action.assert_called_once()

    def test_snapshot_and_restore_keep_queued_job_and_pause(self):
        self.db.set_paused(True)
        def enqueue(db):
            return db.enqueue("offline-test", {"sample": 1}, idempotency_key="dry-run")
        job = enqueue(self.db)
        self.remember()
        snap = self.db.create_backup()
        new = self.path.with_name("isolated.sqlite3")
        backup.restore_to_new_file(snap, new)
        with self.assertRaises(FileExistsError):
            backup.restore_to_new_file(snap, self.path)
        with closing(Store(new)) as restored:
            self.assertTrue(restored.is_paused())
            backup.verify_database(restored.db)
            self.assertEqual(job, enqueue(restored))
            self.assertEqual(restored.db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)
            restored.set_paused(False)
        self.assertTrue(self.db.is_paused())
        self.assertEqual(job, enqueue(self.db))
