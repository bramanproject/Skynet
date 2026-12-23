"""Offline simulation of the owner approval path. Never call GitHub or a bot."""
import base64
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from skynet_runtime import mission, owner_plan as plan, plan_pr
from skynet_runtime.store import Store

BASE, TOP = "a"*40, "b"*40
ROOT = plan_pr.ROOT


class PlanProposal(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Store(Path(folder.name) / "test.sqlite3")
        self.addCleanup(self.db.close)
        self.db.set_chat_access(42, True)
        self.live = dict(priorities={}, tasks=[], reviews=[])
        self.base = BASE
        self.ref = self.next_plan = self.branch = None
        self.prs, self.writes = [], []
        self.private = self.protected = True
        self.checks = [dict(context=name, integration_id=15368) for name in ("python-tests", "container-smoke")]
        self.rules = [dict(type=kind) for kind in ("pull_request", "deletion", "non_fast_forward")]
        self.rules.append(dict(type="required_status_checks", parameters=dict(
            strict_required_status_checks_policy=True, required_status_checks=self.checks)))
        self.ruleset = dict(id=29, source_type="Repository", source=plan._REPO, target="branch",
                            enforcement="active", bypass_actors=[], rules=self.rules)
        self.active = [dict(r, ruleset_id=29, ruleset_source=plan._REPO,
                            ruleset_source_type="Repository") for r in self.rules]
        self.failed = None
        self.files = [dict(filename=plan.PATH, status="modified")]
        self.auth = SimpleNamespace(telegram_allowed_user_ids={42})
        self.after = lambda: None
        payload = dict(owner_task="обычно", reviewed_plan=mission.plan_version(self.live).hex(),
                       text="untrusted input")
        with self.db.db:
            self.db.db.execute("""INSERT INTO jobs(kind,payload,status,created_at,priority,owner_telegram_user_id,result)
                                  VALUES('deepseek_chat',?,'done',?,10,42,'Разбор поручения #1 · пример')""",
                               (json.dumps(payload), self.db.now()))
        for mock in (patch.dict(os.environ, RAILWAY_GIT_BRANCH="main", RAILWAY_GIT_COMMIT_SHA=BASE, SKYNET_GITHUB_TOKEN="test"),
                     patch.object(plan, "_request", side_effect=self.transport), patch.object(plan, "_remote", None),
                     patch.object(plan, "_next", 0), patch("skynet_runtime.release._fetch_head", side_effect=AssertionError)):
            mock.start()
            self.addCleanup(mock.stop)

    def approve(self, title="Проверить очередь"):
        return plan.handle(self.db, self.auth, 42, "/approve 1 " + title)

    def transport(self, method, path, body=None):
        if method == "GET":
            if path == ROOT:
                return dict(full_name=plan._REPO, private=self.private)
            if path == ROOT + "/branches/main":
                return dict(name="main", protected=self.protected, commit=dict(sha=self.base),
                            protection=dict(required_status_checks=dict(contexts=[])))
            if path == ROOT + "/rules/branches/main":
                return self.active
            if path == ROOT + "/rulesets/29":
                return self.ruleset
            if path == ROOT + "/contents/" + plan.PATH + "?ref=" + self.base:
                return self.live
            if path.startswith(ROOT + "/pulls?state=all&sort=created&direction=desc&per_page=1&head=bramanproject:"):
                branch = path.split(":")[-1]
                self.assertEqual(branch, "work/owner-plan")
                self.assertEqual(self.branch or branch, branch)
                self.branch = branch
                return self.prs
            if path == ROOT + "/git/ref/heads/" + self.branch:
                if self.ref is None:
                    raise plan.MissingRef
                return self.ref
            if path == ROOT + "/commits/" + BASE:
                return dict(sha=BASE, parents=[dict(sha="d"*40)], files=[])
            if path == ROOT + "/commits/" + TOP:
                return dict(sha=TOP, parents=[dict(sha=BASE)], files=self.files)
            if path == ROOT + "/contents/" + plan.PATH + "?ref=" + TOP:
                return self.next_plan
            self.fail(path)
        self.assertEqual(method, "POST")
        self.writes.append(path)
        change = json.loads(body)
        if path == ROOT + "/git/refs":
            self.assertEqual(change, dict(ref="refs/heads/" + self.branch, sha=BASE))
            self.ref = dict(ref=change["ref"], object=dict(type="commit", sha=BASE))
            result = self.ref
        elif path == "/graphql":
            change = change["variables"]["input"]
            self.assertEqual(change["branch"], dict(repositoryNameWithOwner=plan._REPO, branchName=self.branch))
            self.assertEqual(change["expectedHeadOid"], BASE)
            self.assertEqual(self.ref["object"]["sha"], BASE)
            addition, = change["fileChanges"]["additions"]
            self.assertEqual(addition["path"], plan.PATH)
            self.next_plan = json.loads(base64.b64decode(addition["contents"]))
            self.assertNotIn("untrusted input", str(self.next_plan))
            self.ref["object"]["sha"] = TOP
            result = dict(data=dict(createCommitOnBranch=dict(commit=dict(oid=TOP))))
        else:
            self.assertEqual(path, ROOT + "/pulls")
            self.assertEqual((change["base"], change["head"], change["draft"]), ("main", self.branch, True))
            repo = dict(full_name=plan._REPO)
            result = dict(state="open", number=9, base=dict(repo=repo, ref="main", sha=BASE),
                          head=dict(repo=repo, ref=self.branch, sha=TOP))
            self.prs.append(result)
        self.after()
        if self.failed == path:
            raise TimeoutError
        return result

    def test_only_merged_plan_is_active(self):
        self.assertFalse(plan.enabled())
        self.assertTrue(plan.plan_connected())
        self.assertNotEqual(plan._cache_key(), plan._CACHE)
        plan.refresh(self.db)
        self.assertIn("PR №9", self.approve())
        self.assertIn("PR №9", self.approve())
        self.assertEqual(plan.current()["tasks"], [])
        self.assertEqual(self.live["tasks"], [])
        self.assertEqual(self.writes, [ROOT + "/git/refs", "/graphql", ROOT + "/pulls"])
        self.live = self.next_plan
        self.base = "c"*40
        self.assertIn("уже", self.approve())
        self.assertEqual([t["id"] for t in plan.current()["tasks"]], ["tg-1"])
        self.assertEqual(len(self.writes), 3)

    def test_another_review_cannot_create_parallel_branch_or_overwrite_first(self):
        self.assertIn("PR №9", self.approve())
        with self.db.db:
            self.db.db.execute("""INSERT INTO jobs(kind,payload,status,created_at,priority,owner_telegram_user_id,result)
                                  SELECT kind,payload,status,created_at,priority,owner_telegram_user_id,?
                                  FROM jobs WHERE id=1""", ("Разбор поручения #2 · пример",))
        reply = plan.handle(self.db, self.auth, 42, "/approve 2 Второй разбор")
        self.assertIn("не подтверждена", reply)
        self.assertEqual([t["id"] for t in self.next_plan["tasks"]], ["tg-1"])
        self.assertEqual(self.writes, [ROOT + "/git/refs", "/graphql", ROOT + "/pulls"])

    def test_reuse_only_after_verified_merge_and_clean_ref(self):
        self.prs = [dict(state="closed", merged_at="2026-12-01T12:00:00Z",
                         base=dict(ref="main", repo=dict(full_name=plan._REPO)), head=dict(ref="work/owner-plan", sha=TOP, repo=dict(full_name=plan._REPO)))]
        self.ref = dict(ref="refs/heads/work/owner-plan", object=dict(type="commit", sha=TOP))
        self.assertIn("не подтверждена", self.approve())
        self.assertFalse(self.writes)
        self.ref = None
        self.assertIn("PR №9", self.approve())
        self.assertEqual(self.writes, [ROOT + "/git/refs", "/graphql", ROOT + "/pulls"])

    def test_unknown_commit_result_is_recovered_once(self):
        self.failed = "/graphql"
        self.assertIn("не подтверждена", self.approve())
        self.assertEqual(len(self.writes), 2)
        self.assertIn("PR №9", self.approve())
        self.assertEqual(self.writes.count("/graphql"), 1)

    def test_unknown_pr_result_is_recovered_once(self):
        self.failed = ROOT + "/pulls"
        self.assertIn("не подтверждена", self.approve())
        self.assertIn("PR №9", self.approve())
        self.assertEqual(len(self.writes), 3)

    def test_wrong_title_extra_file_closed_or_foreign_pr_stops(self):
        self.assertIn("PR №9", self.approve())
        self.assertIn("не подтверждена", self.approve("Другое название"))
        self.files.append(dict(filename="unexpected.py", status="added"))
        self.assertIn("не подтверждена", self.approve())
        self.files.pop()
        self.prs[0]["state"] = "closed"
        self.assertIn("не подтверждена", self.approve())
        self.prs[0]["state"] = "open"
        self.prs[0]["head"]["repo"] = dict(full_name="fork/Skynet")
        self.assertIn("не подтверждена", self.approve())
        self.assertEqual(len(self.writes), 3)

    def local(self):
        from skynet_runtime.private_agenda import KEY
        row = self.db.db.execute("SELECT value FROM settings WHERE key=?", (KEY,)).fetchone()
        return json.loads(row[0]) if row else []

    def second(self, reviewed):
        payload = json.dumps(dict(owner_task="срочно", reviewed_plan=mission.plan_version(reviewed).hex()))
        with self.db.db:
            self.db.db.execute("""INSERT INTO jobs(kind,payload,status,created_at,priority,owner_telegram_user_id,result)
                VALUES('deepseek_chat',?,'done',?,0,42,'Разбор поручения #2 · пример')""",
                (payload, self.db.now()))

    def test_public_approval_is_local_not_a_job_or_an_action(self):
        from skynet_runtime import autonomy, owner_cycle, plan_checks, portfolio
        self.private = False
        before = self.db.db.execute("SELECT * FROM jobs").fetchall()
        self.assertIn("на сервере", self.approve())
        self.assertEqual(self.local(), [dict(id="tg-1", source="telegram", section="tg", priority="normal",
                                             title="Проверить очередь", status="planned")])
        self.assertIn("Проверить очередь", owner_cycle.snapshot(self.db, "план"))
        self.assertNotIn("Проверить очередь", str(mission.plan_facts(plan.current())))
        self.assertEqual(plan.current()["tasks"], self.local())
        for select in (autonomy.tasks, plan_checks.eligible, portfolio.select):
            self.assertEqual(select(plan.current()), {})
        self.assertEqual(self.db.db.execute("SELECT * FROM jobs").fetchall(), before)
        self.assertFalse(self.live["tasks"] or self.writes)
        self.assertNotIn("Проверить очередь", str(plan._request.call_args_list))

    def test_private_entries_survive_restart_without_crossing_branches(self):
        self.private = False
        self.assertIn("на сервере", self.approve())
        self.db.close()
        self.db = Store(self.db.path)
        self.addCleanup(self.db.close)
        plan._remote = None
        with patch.dict(os.environ, RAILWAY_GIT_BRANCH=plan._BRANCH):
            plan.restore(self.db)
            self.assertIsNone(plan._remote)
        plan.restore(self.db)
        self.assertTrue(plan.current().cached)
        self.assertIn("Проверить очередь", plan.panel())
        plan.refresh(self.db)
        self.assertEqual(plan.current()["tasks"], self.local())
        self.assertIn("уже", self.approve())
        self.assertIn("не совпадает", self.approve("Другой вариант"))
        self.assertEqual(len(self.local()), 1)
        self.assertFalse(self.writes)

    def test_prior_review_must_cover_local_rows_and_hidden_remote_fields(self):
        self.private = False
        self.second(self.live)
        self.approve()
        cmd = "/approve 2 Следующая проверка"
        self.assertIn("изменился", plan.handle(self.db, self.auth, 42, cmd))
        with self.db.db:
            payload = json.dumps(dict(owner_task="срочно", reviewed_plan=mission.plan_version(plan.current()).hex()))
            self.db.db.execute("UPDATE jobs SET payload=? WHERE id=2", (payload,))
        self.live["reviews"].append({"id": "unknown"})
        self.assertIn("изменился", plan.handle(self.db, self.auth, 42, cmd))
        self.live["reviews"].clear()
        self.assertIn("на сервере", plan.handle(self.db, self.auth, 42, cmd))
        self.assertEqual([r["id"] for r in plan.ordered(plan.current())], ["tg-2", "tg-1"])
        self.assertFalse(self.writes)

    def test_no_local_rows_exported_on_later_private_pr(self):
        self.private = False
        self.approve()
        self.second(plan.current())
        self.private = True
        self.assertIn("PR №9", plan.handle(self.db, self.auth, 42, "/approve 2 Ещё один шаг"))
        self.assertEqual([r["id"] for r in self.next_plan["tasks"]], ["tg-2"])
        self.assertNotIn("Проверить очередь", str(self.next_plan))
        self.assertEqual([r["id"] for r in self.local()], ["tg-1"])

    def test_public_approval_requires_verified_access_and_revision(self):
        self.private = False
        with patch.dict(os.environ, RAILWAY_GIT_COMMIT_SHA=TOP):
            self.assertIn("не подтверждена", self.approve())
        with patch.dict(self.ruleset, bypass_actors=[dict(actor_id=7)]):
            self.assertIn("не подтверждена", self.approve())
        for bad in (None, 0, "false"):
            self.private = bad
            self.assertIn("не подтверждена", self.approve())
        self.private = False
        with patch.object(plan, "_private_repo", side_effect=[False, True]):
            self.assertIn("не подтверждена", self.approve())
        self.assertFalse(self.local() or self.writes)

    def test_public_approval_rechecks_review_and_authorization_within_transaction(self):
        self.private = False
        def guard():
            self.db.set_chat_access(42, False)
            return False
        with patch.object(plan, "_private_repo", side_effect=guard):
            self.assertIn("не подтверждена", self.approve())
        self.db.set_chat_access(42, True)
        with patch.object(plan, "_review", side_effect=[("normal", mission.plan_version(self.live).hex()), None]):
            self.assertIn("не подтверждена", self.approve())
        self.assertFalse(self.local() or self.writes)

    def test_public_approval_does_not_report_success_if_storage_fails(self):
        self.private = False
        self.db.db.execute("""CREATE TEMP TRIGGER reject_approval BEFORE INSERT ON settings
            WHEN NEW.key GLOB 'owner-telegram:*' BEGIN SELECT RAISE(ABORT, 'test'); END""")
        self.assertIn("не подтверждена", self.approve())
        self.assertFalse(self.local() or self.live["tasks"] or self.writes)
        self.db.db.execute("DROP TRIGGER reject_approval")
        self.assertIn("на сервере", self.approve())
        self.assertEqual(len(self.local()), 1)

    def test_local_rows_cannot_gain_actions_or_clobber_remote_tasks(self):
        from skynet_runtime.private_agenda import KEY
        self.private = False
        self.approve()
        first, = self.local()
        self.live["tasks"] = [dict(first, status="blocked")]
        self.assertIn("нужно решение", self.approve())
        self.assertEqual(len(plan.current()["tasks"]), 1)
        self.live["tasks"][0]["title"] = "Другой вариант"
        self.assertIn("не подтверждена", self.approve())
        self.live["tasks"].clear()
        with self.db.db:
            self.db.db.execute("UPDATE settings SET value=? WHERE key=?",
                               (json.dumps([dict(first, operation="restore-check")]), KEY))
        self.assertIn("не подтверждена", self.approve())
        self.assertFalse(self.writes)

    def test_unprotected_public_paused_or_unreviewed_no_write(self):
        self.protected = False
        self.approve()
        self.private = False
        self.assertIn("не подтверждена", self.approve())
        self.assertFalse(self.local())
        self.private = self.protected = True
        self.checks.pop()
        self.approve()
        self.checks.append(dict(context="container-smoke", integration_id=15368))
        self.db.set_paused(True)
        self.approve()
        self.db.set_paused(False)
        self.live["reviews"].append(dict(id="new"))
        self.assertIn("изменился", self.approve())
        for branch in ("main", plan._BRANCH, "work/owner-plan-1", "dev"):
            with self.assertRaises(ValueError):
                plan._commit(branch, BASE, b"")
        self.assertFalse(self.writes)

    def test_unverified_or_weakened_rules_block_writes(self):
        for obj, key, value in (
            (self.ruleset, "bypass_actors", [dict(actor_id=12)]),
            (self.ruleset, "enforcement", "evaluate"),
            (self.ruleset, "source", "fork/Skynet"),
            (self.ruleset, "rules", self.rules[1:]),
            (self.active[-1], "ruleset_id", -1),
            (self.active[-1], "ruleset_source", "fork/Skynet"),
            (self.active[0], "ruleset_id", 32),
            (self.checks[0], "integration_id", 123),
            (self.rules[-1]["parameters"], "strict_required_status_checks_policy", False),
        ):
            with self.subTest(field=key), patch.dict(obj, {key: value}):
                self.assertIn("не подтверждена", self.approve())
        del self.ruleset["bypass_actors"]
        self.assertIn("не подтверждена", self.approve())
        self.assertFalse(self.writes)

    def test_bypass_added_after_ref_creation_stops_commit(self):
        self.after = lambda: self.ruleset.update(bypass_actors=[dict(actor_id=1)])
        self.assertIn("не подтверждена", self.approve())
        self.assertEqual(self.writes, [ROOT + "/git/refs"])

    def test_no_approval_from_missing_or_different_installed_sha(self):
        for sha in ("", "unknown", TOP):
            with self.subTest(sha=sha), patch.dict(os.environ, RAILWAY_GIT_COMMIT_SHA=sha):
                self.assertIn("не подтверждена", self.approve())
        self.assertFalse(self.writes)

    def test_visibility_changed_before_commit_keeps_only_empty_ref(self):
        with patch.object(plan, "_private_repo", side_effect=[True, True, True, False]):
            self.assertIn("не подтверждена", self.approve())
        self.assertEqual(self.writes, [ROOT + "/git/refs"])
        self.assertIsNone(self.next_plan)

    def test_previous_merge_from_fork_cannot_authorize_branch_reuse(self):
        self.prs = [dict(state="closed", merged_at="2026-12-01T12:00:00Z",
                         base=dict(ref="main", repo=dict(full_name=plan._REPO)),
                         head=dict(ref="work/owner-plan", sha=TOP, repo=dict(full_name="fork/Skynet")))]
        self.assertIn("не подтверждена", self.approve())
        self.assertFalse(self.writes)

    def test_new_main_blocks_reuse_of_old_base(self):
        self.after = lambda: setattr(self, "base", "c"*40)
        self.assertIn("не подтверждена", self.approve())
        self.assertIn("не подтверждена", self.approve())
        self.assertEqual(self.writes, [ROOT + "/git/refs"])

    def test_revoked_after_commit_no_pr(self):
        def revoke():
            if len(self.writes) == 2:
                self.db.set_chat_access(42, False)
        self.after = revoke
        self.assertIn("не подтверждена", self.approve())
        self.assertEqual(self.writes, [ROOT + "/git/refs", "/graphql"])
        self.assertFalse(self.prs)


class PlanTransport(unittest.TestCase):
    @patch.dict(os.environ, SKYNET_GITHUB_TOKEN="test")
    @patch("http.client.HTTPSConnection")
    def test_only_exact_absent_plan_ref_may_start_creation(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 404
        with self.assertRaises(plan.MissingRef):
            plan._request("GET", ROOT + "/git/ref/heads/work/owner-plan")
        for url in (ROOT, ROOT + "/branches/main", ROOT + "/git/ref/heads/work/owner-plan-2"):
            with self.assertRaises(ValueError) as error:
                plan._request("GET", url)
            self.assertNotIsInstance(error.exception, plan.MissingRef)
        response.status = 201
        response.read.return_value = b"{}"
        self.assertEqual(plan._request("POST", ROOT + "/pulls", b"{}"), {})
        with self.assertRaises(ValueError):
            plan._request("POST", "/graphql", b"{}")
