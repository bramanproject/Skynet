import unittest
from unittest.mock import patch
from skynet_runtime import department_briefs as briefs


class Briefs(unittest.TestCase):
    def test_only_active_known_goals_no_private_text_or_stale_results(self):
        plan = {"tasks":[dict(id=k,source="chat",priority="direct",status="planned",title="not exported")
                         for k in [*briefs.SCOPES,"other"]]}
        with patch.object(briefs.owner_plan,"current",return_value=plan):
            results=briefs.collect("abc")
            self.assertEqual(len(results),3)
            self.assertNotIn("not exported",str(results))
            data=dict(enabled=True,briefs=results,revision="abc")
            self.assertEqual(briefs.current(data,"def"),[])
            self.assertEqual(briefs.current(data,"abc"),results)
            plan["tasks"][0]["status"]="blocked"
            plan["tasks"][1]["status"]="done"
            self.assertEqual(briefs.current(data,"abc"),results[2:])
            results[2]["goal"]="replaced"
            self.assertEqual(briefs.current(data,"abc"),[])

    def test_restored_plan_cannot_revalidate_saved_briefs_until_refresh(self):
        tasks = [dict(id=k, source="chat", priority="direct", status="doing")
                 for k in briefs.SCOPES]
        cached = briefs.owner_plan._Plan(dict(tasks=tasks), "2026-12-21T00:00:00Z", True)
        saved = [briefs.prepare((k, "rev")) for k in briefs.SCOPES]
        data = dict(enabled=True, revision="rev", briefs=saved)
        with patch.object(briefs.owner_plan, "current", return_value=cached):
            self.assertEqual(briefs.collect("rev"), [])
            self.assertEqual(briefs.current(data, "rev"), [])
        self.assertEqual(briefs.current(data, "rev", plan=cached), [])
        fresh = dict(tasks=[dict(tasks[0], status="done"), *tasks[1:]])
        self.assertEqual(briefs.current(data, "rev", plan=fresh), saved[1:])
