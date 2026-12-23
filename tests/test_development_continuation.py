import base64
import json
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
from unittest.mock import patch
import unittest

import test_autonomy
from skynet_runtime import autonomy as a, bench, council, continuation, director_pr as pr, owner_plan
from skynet_runtime.store import Store


class FollowThrough(unittest.TestCase):
    setUp = test_autonomy.Progress.setUp

    def prepare(self):
        self.plan.update(json.loads((Path(__file__).resolve().parents[1]/owner_plan.PATH).read_text()))
        self.plan["tasks"] = [t for t in self.plan["tasks"] if t["id"] == pr.TASK]
        self.db.add_director_record(1,1,"decision","разработка PR")
        a.save(self.db, council.key(bench.SYNC), decision="tested", phase="complete",
               result={"checks":144,"method":"pairs"})
        a.save(self.db,a.DRAFT,stage="opened",number=10,base="e"*40,head="f"*40)
        a.save(self.db,"engineering:boundary-v1",stage="opened",number=6)
        self.head="b"*40
        self.draft=dict(number=15,state="open",
                        head=dict(ref=continuation.BRANCH,sha=self.head,repo=dict(full_name=pr._REPO)),
                        base=dict(ref=pr._BRANCH,sha=self.sha))
        self.run=dict(id=42,head_sha=self.head,head_branch=continuation.BRANCH,status="completed",
                      conclusion="success",name="tests",path=".github/workflows/tests.yml")
        self.jobs=[dict(name=n,status="completed",head_sha=self.head,conclusion="success")
                   for n in ("python-tests","container-smoke")]

    def prepare_build(self, *, controls_installed):
        self.prepare()
        # Both the scheduler and the proposal guard inspect the build on disk.
        # Keep their view independent of which tests are in the checkout.
        root = Path(self.db.path).parent / "build"
        files = a.generate()
        if controls_installed:
            files.update(continuation.generate())
        for relative, content in files.items():
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode())
        for module in (a, continuation):
            location = root / "skynet_runtime" / Path(module.__file__).name
            handle = patch.object(module, "__file__", str(location))
            handle.start()
            self.addCleanup(handle.stop)
        self.assertTrue(a.integrated())
        self.assertEqual(continuation.installed(), controls_installed)

    def test_installed_clock_controls_do_not_open_another_draft(self):
        self.prepare_build(controls_installed=True)
        with patch.object(pr, "github") as api, ThreadPoolExecutor(max_workers=2) as pool:
            pending = {}
            for _ in range(8):
                a.tick(self.db, 1, pool, pending)
                wait([future for future, _ in pending.values()])
            steps = {step["code"]: step for step in a.VIEW["steps"]}
            self.assertEqual(steps["controls"]["state"], "done")
            self.assertEqual(steps["controls"]["checks"], 22)
            self.assertFalse({"submit_controls", "verify_controls", "report_controls"} & steps.keys())
            self.assertFalse(a.read(self.db, continuation.DRAFT))
            api.assert_not_called()

    def test_receipt_and_restart_with_old_pilot(self):
        self.prepare_build(controls_installed=False)
        replies=[dict(ref="refs/heads/"+continuation.BRANCH,object=dict(sha=self.sha)),
                 dict(data=dict(createCommitOnBranch=dict(commit=dict(oid=self.head)))),self.draft]
        checked=[self.draft,dict(workflow_runs=[self.run]),dict(jobs=self.jobs)]
        with patch.object(owner_plan,"_read",return_value=(self.sha,self.plan)), \
             patch.object(pr,"github",side_effect=replies+checked*3) as api, \
             ThreadPoolExecutor(max_workers=6) as pool:
            def drain():
                pending={}
                for _ in range(8):
                    a.tick(self.db,1,pool,pending)
                    wait([f for f,k in pending.values()])
                return a.VIEW["steps"][-1]
            step=drain()
            self.assertEqual(step["detail"],"delivery")
            self.assertEqual(a.VIEW["pr"],15)
            changes=api.call_args_list[1].args[2]["variables"]["input"]
            item,=changes["fileChanges"]["additions"]
            self.assertEqual(item["path"],continuation.PATH)
            self.assertEqual(base64.b64decode(item["contents"]).decode(),continuation.generate()[item["path"]])
            self.assertTrue(api.call_args_list[2].args[2]["draft"])
            with patch.object(pr.owner_cycle,"api"):
                pr.owner_cycle.flush(self.db)
            path=self.db.path
            self.db.close()
            self.db=Store(path)
            self.addCleanup(self.db.close)
            with patch.object(a.time,"time",return_value=step["due"]+1):
                self.assertEqual(drain()["state"],"done")
                self.assertEqual(a.VIEW["reason"],"review")
            self.assertEqual(sum(call.args[0]=="POST" for call in api.call_args_list),3)

    def test_single_success_or_stale_commit_does_not_pass_ci(self):
        self.prepare()
        for jobs in (self.jobs[:1], [self.jobs[0],dict(self.jobs[1],head_sha=self.sha)]):
            with patch.object(pr,"github",side_effect=[self.draft,dict(workflow_runs=[self.run]),dict(jobs=jobs)]):
                self.assertEqual(a.check_ci(dict(head=self.head,base=self.sha,number=15),continuation.BRANCH),"waiting")

    def test_plan_must_request_the_followup_and_allow_writes(self):
        self.prepare()
        with patch.object(pr,"github") as api, ThreadPoolExecutor(max_workers=2) as pool:
            self.plan["tasks"][0].pop("next_trial")
            pending={}
            a.tick(self.db,1,pool,pending)
            wait([f for f,k in pending.values()])
            self.assertNotIn("submit_controls",str(a.VIEW))
            self.plan["tasks"][0]["next_trial"]="clock-edits-v1"
            self.db.add_director_record(1,2,"decision","разработка стоп")
            a.tick(self.db,1,pool,pending)
            self.assertFalse(a.VIEW["steps"])
            api.assert_not_called()

    def test_next_work_excludes_stopped_dependencies_and_never_relays_private_content(self):
        plan=dict(tasks=[dict(self.task,id="site-a",source="site",priority="urgent",title="private",section="media"),
                         dict(self.task,id="site-b",source="site",priority="normal",after="missing"),
                         dict(self.task,id="site-c",source="site",priority="urgent",section="core")],
                  reviews=[dict(id="site-c",blocked=True)])
        result=continuation.next_work(plan,[],set())
        self.assertEqual(result,dict(action="handler",area="media",waiting=1,unsupported=1))
        self.assertNotIn("private",str(result))
        result=continuation.next_work(plan,[dict(code="controls",state="blocked")],set())
        self.assertEqual(result["action"],"repair")
