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

    def test_unprotected_public_paused_or_unreviewed_no_write(self):
        self.protected = False
        self.approve()
        self.private, self.protected = False, True
        self.assertIn("приватный", self.approve())
        self.private = True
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
