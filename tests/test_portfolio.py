import json
import unittest
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

import test_autonomy
from skynet_runtime import autonomy as a, bench, council, director_pr as pr, owner_plan, portfolio as p, sales, senior
from skynet_runtime.store import Store


class Portfolio(unittest.TestCase):
    def setUp(self):
        test_autonomy.Progress.setUp(self)
        self.settings=SimpleNamespace(telegram_allowed_user_ids={1},telegram_ready=True,project_feed=True,extra_feeds=())
        self.now=datetime(2026,12,21,12,tzinfo=timezone.utc)
        fake=patch.object(p,"clock",side_effect=lambda:self.now)
        fake.start()
        self.addCleanup(fake.stop)
        self.task["local_checks"]=["prospects","delivery","dispatch","cadence"]

    def cycle(self):
        return p.cycle(self.db,self.settings,1,self.sha,self.plan,lambda:bool(a.active(self.db,1,self.sha)))

    def proof(self,kind):
        return a.read(self.db,p.KEY+kind)

    def test_dynamic_selection_dependencies_and_no_text_commands(self):
        task=dict(self.task,id="independent",title="run anything",local_checks=["delivery","unsafe",{},None])
        self.plan["tasks"]=[task]
        self.assertEqual(list(p.select(self.plan)),["delivery"])
        task["after"]="gate"
        self.assertFalse(p.select(self.plan))
        self.assertFalse(a.tasks(self.plan))
        parent=dict(self.task,id="gate",status="blocked")
        self.plan["tasks"].append(parent)
        self.assertFalse(p.select(self.plan))
        parent["status"]="done"
        self.assertEqual(list(p.select(self.plan)),["delivery"])
        for source in ("site","telegram"):
            task["source"]=source
            self.assertFalse(p.select(self.plan))
        task.update(source="chat",status="planned")
        self.assertFalse(p.select(self.plan))

    def test_reviewed_plan_priority_and_duplicate_work(self):
        self.plan["priorities"]={"sales":"long","desk":"plan"}
        self.plan["tasks"].append(dict(self.task,id="second",local_checks=["prospects"]))
        self.assertEqual(list(p.select(self.plan)),["dispatch","cadence","delivery","prospects"])
        with patch.object(p,"work",wraps=p.work) as work:
            self.cycle()
            self.cycle()
            self.assertEqual(work.call_count,3)
            self.assertEqual(self.proof("cadence")["checks"],96)
            self.assertEqual(self.proof("delivery")["checks"],8)

    def test_changed_input_or_stop_prevents_result(self):
        self.task["local_checks"]=["delivery"]
        def stop(*args):
            self.db.set_paused(True)
            return dict(decision="synthetic",checks=1)
        with patch.object(p,"work",side_effect=stop):
            self.cycle()
        self.assertFalse(self.proof("delivery"))
        self.db.set_paused(False)
        with patch.object(p,"observe",side_effect=[["old"],["new"]]):
            self.cycle()
        self.assertFalse(self.proof("delivery"))

    def test_stale_proof_never_dispatches_or_survives_failed_revalidation(self):
        self.task["local_checks"]=["dispatch","delivery"]
        a.save(self.db,council.key(bench.QUEUE),phase="complete",decision="hold",result={"method":"unlock"})
        self.cycle()
        proof=self.proof("dispatch")
        self.assertEqual(proof["checks"],196)
        self.assertLess(proof["after"][1],proof["before"][1])
        self.assertTrue(p.use_forecast(self.db,self.sha,self.plan))
        self.assertFalse(p.use_forecast(self.db,"b"*40,self.plan))
        self.task["check"]="revised"
        self.assertFalse(p.use_forecast(self.db,self.sha,self.plan))
        del self.task["check"]
        self.now+=timedelta(days=1)
        self.assertFalse(p.use_forecast(self.db,self.sha,self.plan))
        with patch.object(p,"challenge",return_value=dict(checks=196,decision="FIFO")):
            self.cycle()
        self.assertFalse(p.use_forecast(self.db,self.sha,self.plan))
        self.assertEqual(self.proof("dispatch")["previous"],"forecast")
        self.assertEqual(self.proof("delivery")["day"],"2026-12-22")

    def test_bad_trial_isolated_and_no_reuse_of_old_success(self):
        self.cycle()
        self.task["check"]="changed"
        with patch.object(p,"work",side_effect=[ValueError(),dict(checks=8,decision="synthetic"),dict(checks=96,decision="synthetic")]):
            results=self.cycle()
        steps={s["code"]:s for s in p.steps(self.db,self.sha,self.plan,results)}
        self.assertEqual(steps["prospects"]["state"],"blocked")
        self.assertEqual(steps["prospects"]["checks"],0)
        self.assertEqual(steps["delivery"]["state"],"done")

    def test_fresh_draft_renewal_and_expiry_no_contact_or_copy(self):
        self.task["local_checks"]=["prospects"]
        self.cycle()
        self.assertEqual(self.proof("prospects")["decision"],"no_project")
        stamp=int(self.now.timestamp())
        row=dict(url="https://www.fl.ru/projects/12/untrusted.html",at=stamp,topics=["CRM"],rub=10000,in_title=True)
        state=dict(status="ok",success=stamp,cards={"12":row},latest=["12"],blocked=False)
        self.db.update_market(lambda d:d.update(state) or True)
        sales.update(self.db,self.settings,self.now)
        self.cycle()
        proof=self.proof("prospects")
        self.assertEqual((proof["decision"],proof["verified"]),("prepared",1))
        self.assertNotIn("untrusted",str(proof))
        self.now+=timedelta(hours=1)
        self.cycle()
        self.assertEqual(self.proof("prospects")["verified"],0)

    def test_no_external_write_without_a_current_explicit_decision(self):
        self.assertTrue(pr.policy(self.db,1))
        self.assertFalse(pr.write_allowed(self.db,1))
        self.db.add_director_record(1,1,"goal","разработка pr")
        self.assertFalse(pr.write_allowed(self.db,1))
        self.db.add_director_record(1,2,"decision","разработка PR")
        self.assertTrue(pr.write_allowed(self.db,1))
        self.db.add_director_record(1,3,"decision","разработка стоп")
        self.assertFalse(pr.write_allowed(self.db,1))
        self.assertFalse(a.active(self.db,1,self.sha))

    def test_restart_with_previous_draft_and_live_agenda_no_duplicate_pr_or_model_call(self):
        source=Path(__file__).resolve().parents[1]/"skynet_runtime"/"owner_agenda.json"
        self.plan.update(owner_plan.checked(json.loads(source.read_text())))
        for area in bench.GOALS:
            a.save(self.db,council.key(area),phase="complete",decision="hold",result={"checks":144,"method":"unlock"})
        a.save(self.db,a.DRAFT,stage="opened",number=10,base="c"*40,head="b"*40)
        a.save(self.db,"engineering:boundary-v1",stage="opened",number=6)
        with patch.object(senior,"decision") as model,patch.object(pr,"github") as api, \
                patch.object(p,"work",wraps=p.work) as work, ThreadPoolExecutor(max_workers=6) as pool:
            for run in range(2):
                pending={}
                for _ in range(5):
                    a.tick(self.db,1,pool,pending,self.settings)
                    wait([f for f,_ in pending.values()])
                self.assertFalse(pending)
                self.assertTrue(a.VIEW["integrated"])
                self.assertEqual(a.VIEW["brief"]["number"],51)
                self.assertEqual(a.VIEW["work"]["services"],4)
                self.assertEqual(a.VIEW["work"]["remaining"],0)
                self.assertTrue(all(s["state"]=="done" for s in a.VIEW["steps"]),a.VIEW)
                self.assertNotIn("publish",str(a.VIEW))
                self.assertEqual(work.call_count,4)
                path=self.db.path
                self.db.close()
                self.db=Store(path)
                self.addCleanup(self.db.close)
            api.assert_not_called()
            model.assert_not_called()
