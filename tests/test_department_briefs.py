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
