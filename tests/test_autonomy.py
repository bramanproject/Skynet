import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor, wait
from unittest.mock import patch, Mock

from skynet_runtime import autonomy as a, director_pr as pr, owner_plan, senior, processes
from skynet_runtime.store import Store
from skynet_runtime import bench,council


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
            RAILWAY_GIT_BRANCH=pr._BRANCH,RAILWAY_GIT_COMMIT_SHA=self.sha,SKYNET_AUDIT_KEY="fake",DEEPSEEK_API_KEY="fake",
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
        self.plan["tasks"].append(dict(self.task,id=pr.TASK))
        pending={}
        def fake(store,owner,rev,name,task):
            return ("auth" if name=="queue" else "done"),1
        with patch.object(a,"execute",side_effect=fake) as call, ThreadPoolExecutor(max_workers=2) as pool:
            for _ in range(8):
                a.tick(self.db,1,pool,pending)
                wait([f for f,k in pending.values()])
            self.assertEqual(call.call_count,8)
            self.assertEqual(call.call_args.args[3],"handoff")
            a.tick(self.db,1,pool,{})
            self.assertEqual(call.call_count,8)
            self.assertEqual(a.VIEW["reason"],"blocked")

    def test_no_replay_after_lost_write(self):
        self.plan["tasks"].append(dict(self.task,id=pr.TASK))
        a.save(self.db,council.key("drift"),decision="tested",phase="complete",result=dict(method="pairs"))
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
        run=dict(id=42,head_sha="c"*40,head_branch=a.BRANCH,status="completed",conclusion="success",
                 name="tests",path=".github/workflows/tests.yml")
        with patch.object(pr,"github",side_effect=[info,dict(workflow_runs=[run]),info,dict(workflow_runs=[dict(run,head_sha=branch)]),
                dict(jobs=[dict(name=n,status="completed",head_sha=branch,conclusion="success")
                           for n in ("python-tests","container-smoke")])]):
            self.assertEqual(a.check_ci(draft),"waiting")
            self.assertEqual(a.check_ci(draft),"done")

    @staticmethod
    def packet(area="queue"):
        def rows(split):
            return {k:list(bench.score(area,k,split)) for k in bench.METHODS[area]}
        return dict(case=council.VERSION,previous={},hypothesis=Progress.note(area,0),challenge=Progress.note(area,1),
                    trial=rows(0),counter=rows(1))

    @staticmethod
    def note(area,index):
        return dict(method=bench.METHODS[area][index],risk=bench.RISKS[area][index],note="Оценка",next="Контроль")

    def test_gate_needs_two_passes_and_measurements(self):
        p=self.packet()
        self.assertTrue(senior.needs_expert("queue",p))
        for k in p:
            self.assertFalse(senior.needs_expert("queue",{a:v for a,v in p.items() if a!=k}))
        self.assertFalse(senior.needs_expert("drift",self.packet("drift")))
        p["trial"]["FIFO"]=[0,0]
        self.assertFalse(senior.needs_expert("queue",p))

    def test_no_unrequested_fallback(self):
        with patch.object(senior.http.client,"HTTPSConnection") as conn:
            response=conn.return_value.getresponse.return_value
            response.status=404
            response.read.return_value=b'{"error":{"code":"model_not_found"}}'
            self.assertEqual(senior.decision(self.db,"queue","resolve",self.packet(),lambda:True)[0],"model")
            self.assertEqual(conn.call_count,1)
            self.assertEqual(self.db.db.execute("SELECT count(*) FROM model_reservations").fetchone()[0],0)

    def test_rate_and_truncation_are_distinct(self):
        with patch.object(senior.http.client,"HTTPSConnection") as conn:
            resp=conn.return_value.getresponse.return_value
            resp.status=429
            resp.read.return_value=b'{"error":{"code":"rate_limit_exceeded"}}'
            def ask():
                return senior.decision(self.db,"queue","resolve",self.packet(),lambda:True)[0]
            self.assertEqual(ask(),"rate")
            self.assertEqual(ask(),"rate")
            self.assertEqual(conn.call_count,1)
            resp.status=200
            resp.read.return_value=json.dumps(dict(status="incomplete",model=senior.MODEL)).encode()
            with patch.object(senior.time,"time",return_value=4000000000):
                self.assertEqual(ask(),"truncated")
                self.assertEqual(ask(),"truncated")
            self.assertEqual(conn.call_count,2)

    def test_notes_reject_tool_calls_and_personal_content(self):
        for data in [dict(next="https://example.com"),dict(next="nobody@example.org"),dict(code="x"),
                     dict(method="write"),dict(note=""),dict(note="password=test")]:
            with self.assertRaises(ValueError):
                senior.checked("queue",dict(self.note("queue",0),**data))
        self.assertEqual(senior.decode("queue",dict(choices=[dict(finish_reason="stop",message=dict(
            tool_calls=[{}],role="assistant",content=""))]),False)[0],"invalid")

    def test_full_chain_resume_no_payment_on_restart(self):
        def mock(note,expert=False):
            msg=json.dumps(note)
            data=(dict(model=senior.MODEL,status="completed",output=[dict(type="message",content=[dict(type="output_text",text=msg)])],
                       usage=dict(input_tokens=100,output_tokens=150)) if expert else
                  dict(choices=[dict(finish_reason="stop",message=dict(role="assistant",content=msg))]))
            return Mock(status=200,read=Mock(return_value=json.dumps(data).encode()))
        n=self.note
        with patch.object(senior.http.client,"HTTPSConnection") as conn:
            conn.return_value.getresponse.side_effect=[mock(n("queue",0)),mock(n("queue",1)),
                mock(n("queue",2),True),mock(n("queue",0)),mock(n("drift",0)),mock(n("drift",1))]
            for _ in range(2):
                self.assertEqual(council.run(self.db,"queue",lambda:True),("done",144))
                self.assertEqual(council.run(self.db,"drift",lambda:True),("done",288))
            self.assertEqual(conn.call_count,6)
            self.assertEqual([c.args[0] for c in conn.call_args_list].count("api.openai.com"),1)
            self.assertEqual(council.snapshot(self.db,"queue")["expert"],"consulted")
            self.assertEqual(council.snapshot(self.db,"drift")["expert"],"saved")
            self.assertIn("resolve",council.prior(self.db,"queue"))
            self.assertNotIn("Оценка",str(processes.snapshot(self.db)))
            self.assertEqual(self.db.db.execute("SELECT count(*) FROM model_reservations").fetchone()[0],0)
            self.assertEqual(self.db.db.execute("SELECT count(*) FROM usage").fetchone()[0],6)

    def test_lost_paid_response_not_sent_twice(self):
        with patch.object(senior.http.client,"HTTPSConnection") as conn:
            conn.return_value.getresponse.side_effect=TimeoutError
            for _ in range(2):
                self.assertEqual(council.run(self.db,"drift",lambda:True)[0],"uncertain")
            self.assertEqual(conn.call_count,1)
            self.assertEqual(self.db.db.execute("SELECT count(*) FROM usage").fetchone()[0],1)

    def test_resume_partial_notebook(self):
        with patch.object(senior,"decision",side_effect=[("done",self.note("drift",0)),("rate",None),
                                                        ("done",self.note("drift",1))]) as ask:
            self.assertEqual(council.run(self.db,"drift",lambda:True)[0],"rate")
            self.assertEqual(council.run(self.db,"drift",lambda:True)[0],"done")
            self.assertEqual([c.args[2] for c in ask.call_args_list],["hypothesis","challenge","challenge"])

    def test_local_feedback_dedup(self):
        self.db.db.execute("INSERT INTO jobs(kind,payload,status,created_at) VALUES(?,?,?,?)",
                           ("deepseek_chat","secret-payload","done",self.db.now()))
        self.db.db.commit()
        self.assertEqual(council.update_quality(self.db,lambda:True),1)
        self.assertEqual(council.update_quality(self.db,lambda:True),0)
        self.assertNotIn("secret-payload",json.dumps(processes.snapshot(self.db)))

    def test_detector_rejects_invalid_timelines(self):
        for data in ([],[0]*12,list(range(222)),list(range(8))+[float("nan")]):
            with self.assertRaises(ValueError):
                bench.drift(data,data,30,"pairs")

    def test_queue_preserves_dependencies_and_pause(self):
        graph={0:(),1:(),2:(0,1)}
        for k in bench.METHODS["queue"][:-1]:
            self.assertEqual(set(bench.order(a.ready(graph,{}),graph,{0:1,1:2,2:5},k)),{0,1})
        with patch.object(senior.http.client,"HTTPSConnection") as conn:
            self.db.set_paused(True)
            self.assertEqual(senior.decision(self.db,"queue","resolve",self.packet(),lambda:True)[0],"deferred")
            conn.assert_not_called()
