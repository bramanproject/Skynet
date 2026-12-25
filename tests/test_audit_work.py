import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import test_autonomy
from skynet_runtime import audit, audit_work as work, goal_planner as planner, opportunity_book as crm
from skynet_runtime import owner_plan, sales, processes, office
from skynet_runtime.store import Store

NOW = datetime(2026,12,22,12,tzinfo=timezone.utc)
AT = int(NOW.timestamp())


def feed(number, url="https://devremotely.com/jobs/one", **changes):
    row = dict(url=url, topics=["CRM"], at=AT, rub=0, in_title=True)
    state = dict(status="ok", success=AT, latest=[number], cards={number:row})
    state.update(changes)
    return state


class PlannerTests(unittest.TestCase):
    def test_combine_goals_cycle_and_unavailable_capability(self):
        goals = [planner.Goal("left"), planner.Goal("right")]
        graph = {"base":(), "left":("base",), "right":("base",)}
        order = planner.expand(goals,graph)
        self.assertEqual(list(order),["base","left","right"])
        for bad in ({"left":("right",),"right":("left",)},{"left":("left",)},{}):
            with self.assertRaises(ValueError):
                planner.expand(goals,bad)

    def test_shared_graph_limit_includes_unfinished_root(self):
        graph={str(i):() for i in range(128)}
        graph["top"]=tuple(graph)
        with self.assertRaises(ValueError):
            planner.expand([planner.Goal("top")],graph)
        graph["top"]=graph["top"][:-1]
        self.assertEqual(len(planner.expand([planner.Goal("top")],graph)),128)

    def test_ready_priority_cost_and_independent_fallback(self):
        graph = {"a":("prereq",),"b":(),"prereq":()}
        goals = [planner.Goal("a",value=10),planner.Goal("b",value=1)]
        self.assertEqual(planner.choose(goals,graph,{},{}),"prereq")
        self.assertEqual(planner.choose(goals,graph,{"prereq":"blocked"},{}),"b")
        self.assertEqual(planner.choose(goals,graph,{"prereq":"done"},{}),"a")
        self.assertEqual(planner.choose(goals,graph,{},{"prereq":100}),"b")
        goals[1] = planner.Goal("b",priority=-1)
        self.assertEqual(planner.choose(goals,graph,{},{}),"b")
        goals[1] = planner.Goal("b",urgency=20)
        self.assertEqual(planner.choose(goals,graph,{},{}),"b")
        self.assertIsNone(planner.choose(goals,graph,{"b":"done","prereq":"blocked"},{}))


class Opportunities(unittest.TestCase):
    def test_same_listing_separate_status_last_vote_and_expiry(self):
        feeds = {"dev":feed("d11"),"contract":feed("c12","https://devremotely.com/jobs/one/")}
        data = crm.project(feeds,1,NOW)
        self.assertEqual(len(data["records"]),1)
        self.assertEqual(data["records"][0]["sources"],{"dev":"fresh","contract":"fresh"})
        self.assertNotIn("https:",str(data))
        feeds["dev"]["blocked"]=True
        data=crm.project(feeds,1,NOW)
        self.assertEqual(data["records"][0]["sources"],{"dev":"blocked","contract":"fresh"})
        feeds["dev"]["votes"]={"1":{"d11":["CRM",-1]}}
        self.assertEqual(crm.project(feeds,1,NOW)["records"][0]["state"],"rejected")
        self.assertEqual(crm.project(feeds,2,NOW)["records"][0]["state"],"candidate")
        self.assertEqual(crm.project(feeds,2,NOW+timedelta(hours=1))["records"][0]["state"],"inactive")

    def test_missing_and_changed_record(self):
        feeds={"fl":feed("21","https://www.fl.ru/projects/21/name.html"),
               "dev":feed("d1","https://other.invalid/private")}
        data=crm.project(feeds,1,NOW)
        self.assertEqual(len(data["records"]),1)
        self.assertEqual(data["invalid"],1)
        feeds["fl"]["latest"]=[]
        self.assertEqual(crm.project(feeds,1,NOW)["records"][0]["state"],"inactive")
        feeds["fl"]["cards"]["21"]["url"]="https://www.fl.ru/projects/21/renamed.html"
        again=crm.project(feeds,1,NOW)
        self.assertEqual(again["records"][0]["key"],data["records"][0]["key"])


class Production(unittest.TestCase):
    def setUp(self):
        test_autonomy.Progress.setUp(self)
        self.plan.update(json.loads(Path(audit.__file__).with_name("owner_agenda.json").read_text()))
        self.s = SimpleNamespace(telegram_allowed_user_ids={1}, telegram_ready=True,
                                 project_feed=False, extra_feeds=("dev","contract"))
        handle=patch.object(work,"clock",return_value=NOW)
        self.clock=handle.start()
        self.addCleanup(handle.stop)

    def run_work(self,**kwargs):
        return work.cycle(self.db,self.s,1,self.sha,self.plan,**kwargs)

    def seed(self):
        for source,key in (("dev","d11"),("contract","c11")):
            state=feed(key)
            self.db.update_market(lambda d:d.update(state) or True,source)

    def test_combined_result_resumes_and_preserves_privacy(self):
        self.seed()
        with patch("socket.socket",side_effect=AssertionError), patch.object(work,"perform",wraps=work.perform) as execute:
            partial=self.run_work(limit=1)
            self.assertEqual(execute.call_count,1)
            self.assertGreater(partial["remaining"],0)
            path=self.db.path
            self.db.close()
            self.db=Store(path)
            self.addCleanup(self.db.close)
            result=self.run_work()
            self.assertEqual(result["remaining"],0)
            self.assertEqual(result["unique"],1)
            self.assertEqual(result["duplicates"],1)
            self.assertEqual(result["ready"],1)
            self.assertEqual(result["services"],4)
            self.assertEqual(audit.next_brief(self.plan,{},{},audit.local_evidence(result))["number"],53)
            count=execute.call_count
            self.assertEqual(self.run_work(),result)
            self.assertEqual(execute.call_count,count)
            self.assertNotIn("https:",str(result))
            self.assertNotIn("d11",str(result))
            self.assertIsNone(self.db.next_job())
            self.assertEqual(self.db.usage_today(),(0,0))
            self.assertEqual(self.db.financial_summary("RUB")["confirmed_inflows_minor"],0)
            self.clock.return_value += timedelta(hours=2)
            self.assertEqual(self.run_work()["ready"],0)
            self.assertEqual(execute.call_count,count+2)

    def test_owner_crm_alias_page_and_negative_feedback(self):
        self.seed()
        self.db.update_market(lambda d:d["cards"]["c11"].update(url="https://devremotely.com/jobs/one/") or True,"contract")
        lines=sales.panel(self.db,self.s,1,"crm",NOW)
        self.assertIn("кандидатов 1",lines)
        for key in ("d11","c11"):
            self.assertIn("/work "+key,lines)
        self.assertNotIn("https:",lines)
        self.assertEqual(len(sales.candidates(self.db,self.s,1,NOW)),1)
        self.db.update_market(lambda d:d.update(votes={"1":{"d11":["CRM",-1]}}) or True,"dev")
        self.assertFalse(sales.candidates(self.db,self.s,1,NOW))
        self.assertIn("Скрыто владельцем 1",sales.panel(self.db,self.s,1,"crm",NOW))
        with self.assertRaises(PermissionError):
            sales.panel(self.db,self.s,2,"crm",NOW)

    def test_conflicting_services_do_not_become_a_draft(self):
        self.seed()
        self.db.update_market(lambda d:d["cards"]["c11"].update(topics=["API"]) or True,"contract")
        self.assertFalse(sales.candidates(self.db,self.s,1,NOW))
        result=self.run_work()
        self.assertEqual((result["conflicts"],result["ready"]),(1,0))

    def test_blocked_service_does_not_stop_crm_or_loop(self):
        self.seed()
        with patch.object(sales,"sample",side_effect=ValueError("private")) as bad:
            result=self.run_work()
            self.assertEqual(result["unique"],1)
            self.assertEqual(result["ready"],0)
            self.assertTrue(result["blocked"])
            checks=audit.local_evidence(result)
            self.assertIn(61,checks)
            self.assertFalse(set(checks)&{7,9,10})
            self.assertEqual(audit.next_brief(self.plan,{},{},checks)["number"],7)
            count=bad.call_count
            self.run_work()
            self.assertEqual(count,bad.call_count)
            self.assertNotIn("private",str(result))

    def test_export_failure_isolated_and_not_retried_on_same_revision(self):
        with patch("skynet_runtime.export_check.verify",side_effect=ValueError("private")) as bad:
            result = self.run_work()
            self.assertEqual(result["blocked"],["exports"])
            self.assertEqual(result["services"],4)
            self.assertNotIn("private",str(result))
            evidence = audit.local_evidence(result)
            self.assertFalse({44,47}.intersection(evidence))
            self.assertIn(13,evidence)
            self.assertEqual(self.run_work(),result)
            bad.assert_called_once()

    def test_pause_during_step_and_stale_plan(self):
        def stop(*args):
            self.db.set_paused(True)
            return {}
        with patch.object(work,"perform",side_effect=stop):
            self.assertEqual(self.run_work(),{})
        self.assertFalse(self.db.db.execute("SELECT key FROM settings WHERE key LIKE 'audit-work:%'").fetchall())
        self.db.set_paused(False)
        self.plan.cached=True
        self.assertEqual(self.run_work(),{})
        self.plan.cached=False
        self.plan.revision="f"*40
        self.assertEqual(self.run_work(),{})

    def test_changed_evidence_aborts_and_error_isolated(self):
        self.seed()
        original=work.perform
        def expire(*args):
            result=original(*args)
            self.clock.return_value += timedelta(hours=2)
            return result
        with patch.object(work,"perform",side_effect=expire):
            self.assertEqual(self.run_work(),{})
        self.assertEqual(self.run_work()["ready"],0)

    def test_owner_revokes_during_action_and_independent_recovery(self):
        self.seed()
        original=work.perform
        def revoke(*args):
            result=original(*args)
            self.db.add_director_record(1,111,"decision","разработка стоп")
            return result
        with patch.object(work,"perform",side_effect=revoke):
            self.assertEqual(self.run_work(),{})
        self.assertEqual(self.run_work(),{})
        self.db.add_director_record(1,112,"decision","разработка PR")
        self.assertEqual(self.run_work()["ready"],1)

    def test_two_connections_cannot_replace_newer_checkpoint(self):
        self.seed()
        other=Store(self.db.path)
        self.addCleanup(other.close)
        original=work.perform
        def race(*args):
            with patch.object(work,"perform",side_effect=original):
                self.assertEqual(work.cycle(other,self.s,1,self.sha,self.plan)["ready"],1)
            return original(*args)
        with patch.object(work,"perform",side_effect=race):
            self.assertEqual(self.run_work(),{})
        with patch.object(work,"perform",side_effect=AssertionError):
            self.assertEqual(self.run_work()["ready"],1)

    def test_controlled_receipt_is_visible_without_listing_data(self):
        self.seed()
        result=self.run_work()
        data=dict(at=NOW.isoformat(),development=True,workers=8,capacity=8,paused=False,
                  sha=self.sha,queued=0,active=[],cycle=dict(work=result))
        page=office.render(data,self.plan).decode()
        self.assertIn("проверенной услуге 1",page)
        self.assertIn("Недостающий навык", page)
        self.assertIn("Где остановились",page)
        self.assertIn("Сверить две таблицы",page)
        self.assertIn("Разработка · №53 · Проверить пример из официальной документации",page)
        self.assertNotIn("Адрес клиента",page)
        self.assertNotIn("devremotely",page)
        self.assertNotIn("d11",page)
        self.assertIn("уникальных карточек 1",processes.work_summary(result))

    def test_work_is_invalidated_by_change_of_agenda(self):
        self.seed()
        original=work.perform
        def replace(*args):
            result=original(*args)
            new=owner_plan._Plan(self.plan.copy(),"",False)
            new.revision=self.sha
            owner_plan._remote=new
            return result
        with patch.object(work,"perform",side_effect=replace):
            self.assertFalse(self.run_work())
        self.assertFalse(self.db.db.execute("SELECT key FROM settings WHERE key LIKE 'audit-work:%'").fetchall())
