import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor, wait
from unittest.mock import patch, Mock

from skynet_runtime import autonomy as a, director_pr as pr, owner_plan, senior, processes
from skynet_runtime.store import Store


class Progress(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=Store(tmp.name+"/db")
        self.addCleanup(self.db.close)
        self.sha="a"*40
        self.task=dict(id=a.TASK,source="chat",priority="direct",status="doing",title="local")
        self.plan=owner_plan._Plan(dict(tasks=[self.task]),"",False)
        self.plan.revision=self.sha
        for obj,attr,value in [(owner_plan,"_remote",self.plan),(senior,"USED",""),(processes,"AUDIT",""),(a,"VIEW",a.VIEW)]:
            handle=patch.object(obj,attr,value)
            handle.start()
            self.addCleanup(handle.stop)
        env=patch.dict(os.environ,SKYNET_BRIDGE="u"*45,SKYNET_MAP_TOKEN="v"*45,SKYNET_GITHUB_TOKEN="dummy",
            RAILWAY_GIT_BRANCH=pr._BRANCH,RAILWAY_GIT_COMMIT_SHA=self.sha,SKYNET_AUDIT_KEY="fake",
            SKYNET_AUDIT_MODEL=senior.MODEL,SKYNET_AUDIT_DAILY_USD="1",SKYNET_AUDIT_MONTHLY_USD="10")
        env.start()
        self.addCleanup(env.stop)

    def test_local_experiments(self):
        for name in ("matrix","generate","isolation","routing","identity"):
            self.assertGreater(a.experiment(name,self.sha),0)
        self.assertEqual(len(a.vectors()),250)
        self.assertNotIn("dummy",a.generate())

    def test_stop_cache_and_plan_change(self):
        self.assertIn(a.TASK,a.active(self.db,1,self.sha))
        self.plan.cached=True
        self.assertFalse(a.active(self.db,1,self.sha))
        self.plan.cached=False
        self.task["status"]="blocked"
        self.assertFalse(a.active(self.db,1,self.sha))
        self.assertNotEqual(a.checkpoint(self.sha,"matrix",self.task),
                            a.checkpoint(self.sha,"matrix",dict(self.task,check="different")))

    def test_followthrough_restart_and_failed_lane(self):
        pending={}
        def fake(store,owner,rev,name,task):
            return ("auth" if name=="scheduler" else "done"),1
        with patch.object(a,"execute",side_effect=fake) as call, ThreadPoolExecutor(max_workers=2) as pool:
            for _ in range(8):
                a.tick(self.db,1,pool,pending)
                wait([f for f,k in pending.values()])
            self.assertEqual(call.call_count,6)
            self.assertEqual(call.call_args.args[3],"handoff")
            a.tick(self.db,1,pool,{})
            self.assertEqual(call.call_count,6)
            self.assertEqual(a.VIEW["reason"],"blocked")

    def test_no_replay_after_lost_write(self):
        with patch.object(owner_plan,"_read",return_value=(self.sha,self.plan)),patch.object(pr,"github",side_effect=TimeoutError) as gh:
            with self.assertRaises(TimeoutError):
                a.proposal(self.db,self.sha,lambda:True)
            self.assertEqual(a.proposal(self.db,self.sha,lambda:True),"uncertain")
            self.assertEqual(gh.call_count,1)

    def test_exact_ci(self):
        branch="b"*40
        draft=dict(head=branch,base=self.sha,number=8)
        info=dict(number=8,state="open",head=dict(ref=a.BRANCH,sha=branch,repo=dict(full_name=pr._REPO)),
                  base=dict(ref=pr._BRANCH,sha=self.sha))
        run=dict(head_sha="c"*40,head_branch=a.BRANCH,status="completed",conclusion="success",
                 name="tests",path=".github/workflows/tests.yml")
        with patch.object(pr,"github",side_effect=[info,dict(workflow_runs=[run]),info,dict(workflow_runs=[dict(run,head_sha=branch)])]):
            self.assertEqual(a.check_ci(draft),"waiting")
            self.assertEqual(a.check_ci(draft),"done")

    def test_explicit_model_fallback_and_real_response_shape(self):
        def response(status,data):
            return Mock(status=status,read=Mock(return_value=json.dumps(data).encode()))
        good=dict(status="completed",model="gpt-6.2-sol",usage=dict(input_tokens=120,output_tokens=50),
                  output=[dict(type="message",content=[dict(type="output_text",text="Проверить паузу")])])
        with patch.object(senior.http.client,"HTTPSConnection") as conn:
            conn.return_value.getresponse.side_effect=[response(404,dict(error=dict(code="model_not_found"))),response(200,good)]
            for _ in range(2):
                self.assertEqual(senior.review(self.db,"scheduler",senior.SPEC),"queued")
            self.assertEqual(conn.call_count,2)
            self.assertEqual(senior.USED,"gpt-6.2-sol")
            self.assertEqual(self.db.db.execute("SELECT count(*) FROM model_reservations").fetchone()[0],0)

    def test_rate_and_truncation_are_distinct(self):
        with patch.object(senior.http.client,"HTTPSConnection") as conn:
            resp=conn.return_value.getresponse.return_value
            resp.status=429
            resp.read.return_value=b'{"error":{"code":"rate_limit_exceeded"}}'
            self.assertEqual(senior.review(self.db,"scheduler",senior.SPEC),"rate")
            self.assertEqual(conn.call_count,1)
            resp.status=200
            resp.read.return_value=b'{"status":"incomplete"}'
            self.assertEqual(senior.review(self.db,"scheduler",senior.SPEC),"truncated")
            self.assertEqual(senior.review(self.db,"scheduler",senior.SPEC),"uncertain")
            self.assertEqual(conn.call_count,2)
