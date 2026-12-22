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

    def test_replay_uses_live_priority_once_per_task(self):
        routes, engineering, media = briefs.SCOPES
        tasks = [dict(id=k, source="chat", priority="urgent", status="doing")
                 for k in (engineering, media, routes)]
        tasks[1]["priority"] = "direct"
        saved = [briefs.prepare((k, "r")) for k in briefs.SCOPES]
        data = dict(enabled=True, revision="r", briefs=saved + saved)
        result = briefs.current(data, "r", plan=dict(tasks=tasks))
        self.assertEqual(result, [saved[2], saved[1], saved[0]])
        self.assertEqual(data["briefs"], saved + saved)

    def test_bad_cache_item_does_not_hide_an_independent_brief(self):
        tasks = [dict(id=k, source="chat", priority="direct", status="planned")
                 for k in briefs.SCOPES]
        one, two, three = [briefs.prepare((k, "r")) for k in briefs.SCOPES]
        data = dict(enabled=True, revision="r")
        for broken in (None, [], {"id": []}, dict(one, goal="changed")):
            data["briefs"] = [broken, dict(two, revision="old"), three]
            self.assertEqual(briefs.current(data, "r", plan=dict(tasks=tasks)), [three])
        data["briefs"] = None
        self.assertEqual(briefs.current(data, "r", plan=dict(tasks=tasks)), [])

    def test_waiting_brief_is_skipped_until_done_and_rechecked_on_replay(self):
        routes, engineering, media = briefs.SCOPES
        tasks = [dict(id=key, source="chat", priority="direct", status="doing")
                 for key in (media, routes, engineering)]
        tasks[0]["after"] = "dependency"
        plan = dict(tasks=tasks)
        ready = [briefs.prepare((k, "rev")) for k in (media, routes, engineering)]
        data = dict(enabled=True, revision="rev", briefs=ready)
        with patch.object(briefs.owner_plan, "current", return_value=plan):
            self.assertEqual(briefs.collect("rev"), ready[1:])
            parent = dict(tasks[1], id="dependency")
            tasks.append(parent)
            for status in ("blocked", "planned", "doing", "done", "blocked"):
                parent["status"] = status
                expected = ready if status == "done" else ready[1:]
                with self.subTest(status=status):
                    self.assertEqual(briefs.collect("rev"), expected)
                    self.assertEqual(briefs.current(data, "rev"), expected)
        self.assertEqual(data["briefs"], ready)

    def test_malformed_dependency_does_not_hide_an_independent_task(self):
        routes, _, media = briefs.SCOPES
        valid = dict(id=routes, source="chat", priority="direct", status="planned")
        plan = dict(tasks=[dict(valid, id=media, after=[]), valid])
        saved = [briefs.prepare((key, "rev")) for key in (media, routes)]
        data = dict(enabled=True, revision="rev", briefs=saved)
        with patch.object(briefs.owner_plan, "current", return_value=plan):
            self.assertEqual(briefs.collect("rev"), saved[1:])
            self.assertEqual(briefs.current(data, "rev"), saved[1:])
