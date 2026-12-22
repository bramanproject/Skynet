import unittest
from unittest.mock import patch
from skynet_runtime import capability_gap as gap


class CapabilityReview(unittest.TestCase):
    def test_existing_adapter_and_novel_schema(self):
        with patch("socket.socket",side_effect=AssertionError):
            result=gap.project_report()
        self.assertEqual(result["matches"],dict(basic="strict",wide="select"))
        item,=result["gaps"]
        self.assertEqual(item["case"],"mapping")
        self.assertTrue(all(item[k] for k in ("goal","inputs","output","acceptance","rollback")))
        self.assertIn("telegram",item["impact"]["affected"])
        self.assertNotIn("@example",str(item))
        self.assertNotIn("Выручка",str(item))

    def test_alias_instead_of_duplicate_tool(self):
        variant=gap.Layout(("Сумма","Почта"),1,0,",")
        with patch.dict(gap.EXAMPLES,{"variant":variant}):
            self.assertEqual(gap.review()["variant"]["via"],"aliases")

    def test_negative_examples_and_changed_order(self):
        rows=list(gap.examples(gap.WIDE))
        self.assertEqual(len(rows),4)
        self.assertNotEqual(rows[0][0],list(gap.examples(gap.BASIC))[0][0])
        def bad_adapter(raw):
            return b"email;amount\\na@example.test;5"
        self.assertEqual(gap.diagnose(gap.WIDE,[("bad",bad_adapter)])["state"],"gap")
        with self.assertRaises(ValueError):
            list(gap.examples(gap.Layout(("a","b"),0,0)))

    def test_impact_cycle_and_orphan(self):
        graph={"a":["b"],"b":["a"],"c":["b"],"other":[]}
        self.assertEqual(gap.impact(graph,"a")["affected"],["b","c"])
        with self.assertRaises(ValueError):
            gap.impact(graph,"unknown")
