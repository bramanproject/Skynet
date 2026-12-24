import hashlib
import hmac
import json
import os
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from skynet_runtime import dev_engine as dev, director_pr as pr, owner_web, processes, web_dialogue
from skynet_runtime.store import Store
from skynet_runtime.main import _worker_loop, WORKER_COUNT


class Live(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.db=Store(root.name+"/db")
        self.addCleanup(self.db.close)
        self.settings=SimpleNamespace(telegram_allowed_user_ids={42},telegram_ready=False,
                                      deepseek_key="dummy",funded_model_ready=False)
        self.sha="a"*40
        env=patch.dict(os.environ, SKYNET_BRIDGE="y"*45,SKYNET_GITHUB_TOKEN="dummy",RAILWAY_GIT_BRANCH=pr._BRANCH,
                       RAILWAY_GIT_COMMIT_SHA=self.sha,SKYNET_AUDIT_KEY="")
        env.start()
        self.addCleanup(env.stop)

    def test_alias_and_precedence(self):
        with patch.dict(os.environ,KYNET_AUDIT_KEY="local",SKYNET_AUDIT_KEY=""):
            self.assertEqual(dev.senior.audit_key(),"local")
            os.environ["SKYNET_AUDIT_KEY"]="primary"
            self.assertEqual(dev.senior.audit_key(),"primary")

    def test_private_endpoint_and_signature(self):
        from io import BytesIO
        app=owner_web.application(self.db,self.settings)
        def read(cookie="",body=None,sig=""):
            status=[]
            env=dict(HTTP_HOST=owner_web.HOST,REQUEST_METHOD="GET",PATH_INFO="/api/owner",
                     HTTP_COOKIE=cookie,QUERY_STRING="processes=1")
            if body:
                env.update(REQUEST_METHOD="POST",PATH_INFO="/owner-processes",CONTENT_LENGTH=str(len(body)),
                           QUERY_STRING="",HTTP_X_OWNER_SIGNATURE=sig)
                env["wsgi.input"]=BytesIO(body)
            result=app(env,lambda s,h:status.append(s))
            return int(status[0][:3]),result[0]
        self.assertEqual(read()[0],401)
        self.db.enqueue("secretLabel",{"token":"private-payload"})
        owner_web._sessions["test"]=time.monotonic()+20
        self.addCleanup(owner_web._sessions.pop,"test",None)
        with processes.track("secretLabel",1):
            status,data=read(owner_web.COOKIE+"=test")
            self.assertEqual(status,200)
            self.assertEqual(json.loads(data)["queued"],1)
            self.assertNotIn(b"secretLabel",data)
            self.assertNotIn(b"private-payload",data)
        for age,code in ((60,403),(0,200)):
            raw=str(int(time.time())-age).encode()
            sig=hmac.new(b"y"*45,b"process-v1\n"+raw,hashlib.sha256).hexdigest()
            self.assertEqual(read(body=raw,sig=sig)[0],code)
            self.assertEqual(read(body=raw,sig="0"*64)[0],403)

    def test_parallel_and_next_immediately(self):
        stop=threading.Event()
        release=threading.Event()
        barrier=threading.Barrier(WORKER_COUNT+1)
        done=threading.Event()
        def run(job):
            if job["id"]==9:
                done.set()
            else:
                barrier.wait(8)
                release.wait(8)
            return "ok"
        agent=SimpleNamespace(run_job=run)
        pool=[threading.Thread(target=_worker_loop,args=(i,self.db,agent,None,self.settings,processes.LOG,stop)) for i in range(WORKER_COUNT)]
        for t in pool:
            t.start()
        try:
            for lane in ("revenue","delivery")*2+("operations","engineering","research","core","engineering"):
                self.db.enqueue("test",{},lane=lane)
            barrier.wait(8)
            state=processes.snapshot(self.db,self.settings)
            self.assertEqual((state["leased"],state["queued"]),(8,1))
            release.set()
            self.assertTrue(done.wait(2))
        finally:
            stop.set()
            release.set()
            self.db.wake_workers()
            for t in pool:
                t.join(3)

    def test_old_council_model_is_not_the_current_director(self):
        with self.db._db_lock, self.db.db:
            self.db.db.execute("INSERT INTO settings VALUES(?,?)", ("council:last-model","gpt-5.4"))
        with patch.dict(os.environ,RAILWAY_GIT_BRANCH="main",SKYNET_SELF_BUILD="v1",
                        SKYNET_AUDIT_MODEL=dev.senior.MODEL,SKYNET_AUDIT_KEY="placeholder",
                        SKYNET_AUDIT_DAILY_USD="1",SKYNET_AUDIT_MONTHLY_USD="2"), \
                patch.object(dev.senior,"USED",""), patch.object(processes,"AUDIT","auth"):
            state = processes.snapshot(self.db,self.settings)
            self.assertEqual((state["senior"],state["model"],state["requestedModel"]),("auth","","GPT-6.3 Astra"))
            dev.senior.USED=dev.senior.MODEL
            self.assertEqual(processes.snapshot(self.db,self.settings)["model"],"GPT-6.3 Astra")

    def test_one_draft_and_moved_base(self):
        self.db.add_director_record(42,1,"decision","Разработка PR")
        plan=dict(tasks=[dict(id=pr.TASK,source="chat",priority="direct",status="doing",pilot="cadence-v1")])
        rows=dev.media()
        self.assertEqual(len(rows),18)
        self.assertTrue(dev.candidate(rows).startswith("import unittest"))
        head="b"*40
        with patch.object(pr.owner_plan,"_read",return_value=(head,plan)) as read,patch.object(pr,"github") as gh:
            with self.assertRaises(PermissionError):
                dev.propose(self.db,42,rows)
            gh.assert_not_called()
            read.return_value=self.sha,plan
            gh.side_effect=[dict(ref="refs/heads/"+dev.BRANCH,object=dict(sha=self.sha)),
                {"data":{"createCommitOnBranch":{"commit":{"oid":head}}}},
                dict(number=5,head=dict(sha=head,ref=dev.BRANCH),base=dict(sha=self.sha,ref=pr._BRANCH))]
            for _ in range(2):
                dev.propose(self.db,42,rows)
            self.assertEqual(gh.call_count,3)
            self.assertTrue(gh.call_args.args[2]["draft"])
            self.assertEqual(processes.snapshot(self.db,self.settings)["draftPR"],5)

    def test_chat_uses_real_state(self):
        self.db.set_chat_access(42,True)
        pr.save(self.db,dict(stage="opened",number=4))
        msg=dict(kind="ask",at=int(time.time()),id=str(uuid4()),message="Теперь ты самостоятельно себя разрабатываешь по плану?")
        with patch.object(web_dialogue.direct_chat,"_dialogue") as model:
            result=web_dialogue.respond(self.db,self.settings,msg)
            self.assertIn("PR №4",result["answer"])
            model.assert_not_called()
