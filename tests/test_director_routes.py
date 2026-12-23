"""Offline route checks on a temporary database, with no cloud calls or real jobs."""
import os
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from skynet_runtime import autonomy, bench, continuation, council, dev_engine, director_pr, owner_plan, processes
from skynet_runtime.store import Store


class DirectorRoutes(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = Store(self.root / "store")
        self.addCleanup(self.db.close)
        self.owner = 1
        self.settings = SimpleNamespace(telegram_allowed_user_ids={self.owner})
        self.sha = "a" * 40
        self.plan = dict(priorities={}, reviews=[], tasks=[
            dict(id=director_pr.TASK, title="Локальная проверка", status="doing", priority="direct",
                 source="chat", pilot="cadence-v1", local_checks=["cadence"], next_trial="clock-edits-v1")])
        self.db.add_director_record(self.owner, 1, "decision", "разработка PR")
        self.http = self.start(patch("http.client.HTTPSConnection", side_effect=AssertionError("network")))
        self.models = self.start(patch.object(council.senior, "decision", side_effect=AssertionError("model")))
        self.start(patch.object(autonomy, "VIEW", {}))
        self.start(patch.object(owner_plan, "_remote", None))
        self.start(patch.dict(os.environ, RAILWAY_GIT_BRANCH="main", RAILWAY_GIT_COMMIT_SHA=self.sha,
                              SKYNET_GITHUB_TOKEN="test", clear=True))
        self.addCleanup(dev_engine.installed_pilots.cache_clear)
        self.sync()

    def start(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def sync(self):
        owner_plan._remember(self.db, self.sha, self.plan)

    def tearDown(self):
        self.http.assert_not_called()
        self.models.assert_not_called()

    def cycles(self):
        pending = {}
        with ThreadPoolExecutor(max_workers=2) as pool:
            for _ in range(6):
                autonomy.tick(self.db, self.owner, pool, pending)
                wait([future for future, _ in pending.values()])
        return {step["code"]: step for step in autonomy.VIEW["steps"]}

    def test_old_drafts_preserved_but_never_replayed_on_main(self):
        keys = (director_pr.KEY, dev_engine.KEY, autonomy.DRAFT, continuation.DRAFT)
        old = dict(stage="opened", number=4, head="b"*40, base="c"*40)
        for key in keys:
            autonomy.save(self.db, key, **old)
        autonomy.save(self.db, council.key(bench.SYNC), phase="complete", result={"checks": 144})
        self.assertFalse(owner_plan.enabled())
        self.assertFalse(director_pr.write_allowed(self.db, self.owner))
        self.assertTrue(dev_engine.permitted(self.db, self.owner))
        with patch.object(director_pr, "github") as git, patch.object(owner_plan, "_read") as remote:
            director_pr.pilot(self.db, self.owner)
            dev_engine.propose(self.db, self.owner, [])
            for _ in range(2):
                steps = self.cycles()
                self.assertTrue(autonomy.VIEW["integrated"])
                self.assertEqual(steps["controls"]["checks"], 22)
                self.assertEqual(steps["drift"]["checks"], 144)
                self.assertEqual(steps["media"]["checks"], 36)
                self.assertFalse({"publish","checks","handoff","submit_controls","verify_controls","report_controls"} & steps.keys())
            git.assert_not_called()
            remote.assert_not_called()
        view = processes.snapshot(self.db, self.settings)
        self.assertTrue(view["development"])
        self.assertIsNone(view["pr"])
        self.assertIsNone(view["draftPR"])
        self.assertIsNone(view["cycle"]["pr"])
        self.assertFalse(view["cycle"]["head"])
        self.assertEqual(owner_plan.current(), self.plan)
        self.assertEqual(self.db.db.execute("SELECT count(*) FROM jobs").fetchone()[0], 0)
        for key in keys:
            self.assertEqual(autonomy.read(self.db, key), old)
        with patch.dict(os.environ, RAILWAY_GIT_BRANCH=director_pr._BRANCH):
            self.assertTrue(director_pr.write_allowed(self.db, self.owner))
            self.assertEqual(processes.snapshot(self.db, self.settings)["pr"], 4)
            director_pr.pilot(self.db, self.owner)

    def test_owner_views_hide_old_pilot_stage_until_rollback(self):
        from skynet_runtime import development, web_dialogue, workshop
        old = dict(stage="opened", number=4)
        director_pr.save(self.db, old)
        with patch.object(workshop, "state", return_value=dict(enabled=True, revision=self.sha)):
            for branch in ("main", "dev", "", director_pr._BRANCH):
                with self.subTest(branch=branch), patch.dict(os.environ, RAILWAY_GIT_BRANCH=branch):
                    stage = "opened" if branch == director_pr._BRANCH else "отключён"
                    panel = development.panel(self.db, self.settings, self.owner)
                    facts = web_dialogue._snapshot(self.db, self.owner)[2]
                    self.assertIn("PR директора · " + stage, panel)
                    self.assertIn("Пилот PR директора · " + stage, facts)
                    self.assertEqual(director_pr.load(self.db), old)

    def test_fresh_database_does_not_recreate_pilots_or_call_model(self):
        steps = self.cycles()
        self.assertEqual(steps["controls"]["checks"], 22)
        self.assertNotEqual(steps["drift"]["state"], "done")
        for key in (director_pr.KEY, dev_engine.KEY, autonomy.DRAFT, continuation.DRAFT, council.key(bench.SYNC)):
            self.assertFalse(autonomy.read(self.db, key))

    def test_each_of_five_files_is_required_for_main(self):
        build = self.root / "build"
        files = {director_pr.PATH: director_pr.PATCH, dev_engine.PATH: dev_engine.candidate(dev_engine.media()),
                 **autonomy.generate(), **continuation.generate()}
        for name, source in files.items():
            file = build / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(source.encode())
        with patch.object(dev_engine, "__file__", str(build / "skynet_runtime/dev_engine.py")):
            self.assertTrue(owner_plan.director_ready())
            for name, source in files.items():
                file = build / name
                file.write_bytes(b"changed")
                self.sync()
                self.assertFalse(owner_plan.director_ready(), name)
                self.assertFalse(autonomy.active(self.db, self.owner, self.sha))
                file.write_bytes(source.encode())
            file.unlink()
            self.sync()
            self.assertFalse(owner_plan.director_ready())
            self.assertEqual(owner_plan.current(), self.plan)

    def test_no_authority_from_old_branch_cache_stale_clock_or_stop(self):
        with patch.dict(os.environ, RAILWAY_GIT_BRANCH=director_pr._BRANCH):
            self.sync()
        self.assertFalse(owner_plan.director_ready())
        self.sync()
        row = owner_plan.current()
        for attr, value in (("cached", True), ("revision", "d"*40), ("stamp", "invalid"),
                            ("stamp", (datetime.now(timezone.utc)-timedelta(minutes=16)).isoformat())):
            with patch.object(row, attr, value):
                self.assertFalse(owner_plan.director_ready())
        for env in (dict(RAILWAY_GIT_BRANCH="dev"), dict(RAILWAY_GIT_BRANCH="work/task"),
                    dict(RAILWAY_GIT_COMMIT_SHA="bad"), dict(SKYNET_GITHUB_TOKEN="")):
            with patch.dict(os.environ, **env):
                self.assertFalse(owner_plan.director_ready())
        self.db.set_paused(True)
        self.assertFalse(dev_engine.permitted(self.db, self.owner))
        self.db.set_paused(False)
        self.db.add_director_record(self.owner, 2, "decision", "разработка стоп")
        self.assertFalse(dev_engine.permitted(self.db, self.owner))

    def test_public_unknown_or_wrong_repo_and_main_never_write(self):
        for path in (director_pr.ROOT+"/git/refs", "/graphql", director_pr.ROOT+"/pulls"):
            with self.assertRaises(PermissionError):
                director_pr.github("POST", path, {})
            with patch.dict(os.environ, RAILWAY_GIT_BRANCH=director_pr._BRANCH):
                for row in (dict(full_name=director_pr._REPO, private=False),
                            dict(full_name="other/Skynet", private=True), {}):
                    with patch.object(owner_plan, "_request", return_value=row) as check:
                        with self.assertRaises(PermissionError):
                            director_pr.github("POST", path, {})
                        check.assert_called_once_with("GET", director_pr.ROOT)
