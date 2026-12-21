import json
import unittest
from concurrent.futures import ThreadPoolExecutor, wait
from unittest.mock import Mock, patch

from skynet_runtime import autonomy as a, council, director_pr as pr, senior, owner_plan, media_sync
from skynet_runtime.store import Store
import test_autonomy


class Recovery(unittest.TestCase):
    setUp = test_autonomy.Progress.setUp

    def reopen(self):
        path = self.db.path
        self.db.close()
        self.db = Store(path)
        self.addCleanup(self.db.close)

    def test_wait_for_installed_revision_without_poisoning_checkpoint(self):
        self.plan.revision = "f"*40
        pending = {}
        with ThreadPoolExecutor(max_workers=2) as pool, patch.object(a,"execute",return_value=("done",1)) as run:
            for _ in range(3):
                a.tick(self.db,1,pool,pending)
                wait([f for f,_ in pending.values()])
            self.assertEqual(run.call_count,0)
            self.assertEqual(a.VIEW["reason"],"sync")
            self.plan.revision = self.sha
            self.reopen()
            for _ in range(3):
                a.tick(self.db,1,pool,pending)
                wait([f for f,_ in pending.values()])
            self.assertEqual(run.call_count,2)

    def test_pause_during_paid_response_reuses_validated_result_only_after_resume(self):
        note=test_autonomy.Progress.note("drift",1)
        def response():
            self.db.set_paused(True)
            msg=dict(role="assistant",content=json.dumps(note))
            return Mock(status=200,read=Mock(return_value=json.dumps(dict(
                choices=[dict(finish_reason="stop",message=msg)],
                usage=dict(prompt_tokens=20,completion_tokens=10))).encode()))
        with patch.object(senior.http.client,"HTTPSConnection") as conn:
            conn.return_value.getresponse.side_effect=response
            def ask():
                return senior.decision(self.db,"drift","challenge",{},lambda:not self.db.is_paused())
            self.assertEqual(ask(), ("deferred",None))
            self.assertIsNone(ask()[1])
            self.reopen()
            self.db.set_paused(False)
            self.assertEqual(ask(),("done",note))
            self.assertEqual(conn.call_count,1)
            self.assertEqual(self.db.db.execute("SELECT COUNT(*) FROM usage").fetchone()[0],1)

    def test_stop_while_opening_connection_no_request(self):
        with patch.object(senior.http.client,"HTTPSConnection") as conn:
            transport = Mock()
            def stop(*args,**kwargs):
                self.db.set_paused(True)
                return transport
            conn.side_effect = stop
            code,_=senior.decision(self.db,"drift","hypothesis",{},lambda:not self.db.is_paused())
            transport.request.assert_not_called()
            self.assertEqual(code,"deferred")
            self.assertEqual(self.db.db.execute("SELECT COUNT(*) FROM model_reservations").fetchone()[0],0)
            self.assertEqual(self.db.db.execute("SELECT COUNT(*) FROM usage").fetchone()[0],0)

    def test_delivery_outage_is_not_permanent(self):
        for n in range(10):
            a.finish(self.db,"tmp","handoff","delivery",0)
        self.assertEqual(a.read(self.db,"tmp")["state"],"retry")
        self.assertGreater(a.read(self.db,"tmp")["due"],0)

    def test_waiting_does_not_consume_error_retries(self):
        for code in ("stale","deferred","retry"):
            a.finish(self.db,"tmp","queue",code,0)
            self.assertEqual(a.read(self.db,"tmp")["state"],"retry")
        self.assertEqual(a.read(self.db,"tmp")["attempts"],1)
        a.finish(self.db,"tmp","queue","uncertain",0)
        self.assertEqual(a.read(self.db,"tmp")["state"],"blocked")

    def test_regular_drops_do_not_hide_rate_mismatch(self):
        for rate,nominal in ((125,120),(120,125),(116,120),(230,240)):
            for every,shift in ((3,1),(3,2),(4,1),(5,1),(6,1)):
                for phase in (0,.2,.6):
                    frames=[round(phase+i*1000/rate) for i in range(300) if (i+shift)%every]
                    self.assertTrue(media_sync.measure(frames,[1],[1],nominal)["wrong_rate"], (rate,every,phase))
                    self.assertFalse(media_sync.measure(frames,[1],[1],rate)["wrong_rate"])

    def test_development_stop_at_tls_handshake_and_after_reply(self):
        def guard():
            return bool(a.active(self.db,1,self.sha))
        self.db.add_director_record(1,10,"decision","Разработка PR")
        with patch.object(senior.http.client,"HTTPSConnection") as conn:
            remote=conn.return_value
            remote.connect.side_effect=lambda:self.db.add_director_record(1,11,"decision","Разработка стоп")
            self.assertEqual(senior.decision(self.db,"drift","hypothesis",{},guard),("deferred",None))
            remote.request.assert_not_called()
            self.assertFalse(guard())
            self.db.add_director_record(1,12,"decision","Разработка PR")
            remote.connect.side_effect=None
            remote.getresponse.side_effect=TimeoutError
            for _ in range(3):
                self.assertEqual(senior.decision(self.db,"drift","hypothesis",{},guard),("uncertain",None))
            self.assertEqual(remote.request.call_count,1)

    def test_legacy_lost_reply_becomes_reconciliation_not_hot_loop(self):
        import hashlib
        body=senior.payload("drift","challenge",{})
        key="council:v1:"+hashlib.sha256(json.dumps(body,ensure_ascii=False).encode()).hexdigest()
        a.save(self.db,key,state="closed",code="stale",note=None)
        with patch.object(senior.http.client,"HTTPSConnection") as api:
            self.assertEqual(senior.decision(self.db,"drift","challenge",{},lambda:True),("uncertain",None))
            api.assert_not_called()

    def test_recovery_through_the_whole_graph_after_response_pause(self):
        self.task["id"]=pr.TASK
        def answer():
            n=test_autonomy.Progress.note("drift",0)
            msg=dict(role="assistant",content=json.dumps(n))
            if transport.request.call_count==1:
                self.db.set_paused(True)
            return Mock(status=200,read=Mock(return_value=json.dumps(dict(
                choices=[dict(finish_reason="stop",message=msg)],
                usage=dict(prompt_tokens=20,completion_tokens=10))).encode()))
        key=a.checkpoint(self.sha,"drift",self.task)
        with patch.object(senior.http.client,"HTTPSConnection") as conn, ThreadPoolExecutor(max_workers=2) as pool:
            transport=conn.return_value
            transport.getresponse.side_effect=answer
            a.save(self.db,a.checkpoint(self.sha,"media",self.task),state="done")
            def spin(n):
                pending={}
                for _ in range(n):
                    a.tick(self.db,1,pool,pending)
                    wait([f for f,_ in pending.values()])
            spin(12)
            self.assertEqual(transport.request.call_count,1)
            row=a.read(self.db,key)
            self.assertEqual((row["state"],row["streak"]),("retry",1))
            self.reopen()
            self.db.set_paused(False)
            with patch.object(a.time,"time",return_value=row["due"]+1),patch.object(pr,"github") as write:
                spin(12)
                write.assert_not_called()
            self.assertEqual(transport.request.call_count,2)
            self.assertEqual(a.read(self.db,key)["state"],"done")
            self.assertEqual(self.db.db.execute("SELECT COUNT(*) FROM usage").fetchone()[0],2)

    def test_verify_owner_ack_after_failure_restart_and_content_collision(self):
        mail=pr.owner_cycle
        uid="drift-"+"a"*24
        def put(body):
            return mail.put(self.db,uid,"report","Липсинк",body)
        with patch.object(mail.owner_web,"upstream",side_effect=[
            TimeoutError,(200,"application/json",'{"id":"another"}'),
            (200,"application/json",json.dumps({"id":uid}))]) as send:
            self.assertTrue(put("one"))
            self.assertFalse(put("two"))
            for _ in range(2):
                mail.flush(self.db)
                self.assertIsNone(mail.receipt(self.db,uid))
            self.reopen()
            mail.flush(self.db)
            self.assertTrue(mail.receipt(self.db,uid))
            self.reopen()
            self.assertTrue(put("one"))
            self.assertFalse(put("two"))
            mail.flush(self.db)
            self.assertEqual(send.call_count,3)
