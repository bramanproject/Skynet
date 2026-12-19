from unittest import TestCase
from pilots.order_exam import CASES, baseline
from skynet_runtime.model_choice import evaluate_group, resolve

GOOD = {str(i):v for i,(_,v) in enumerate(CASES,1)}


class Choice(TestCase):
    def test_joint_reduces_risk(self):
        one, two = dict(GOOD), dict(GOOD)
        one["9"] = "draft"
        two["12"] = "draft"
        rows, best = evaluate_group({"gpt":one, "oss":two})
        self.assertEqual(best,"joint")
        self.assertEqual(rows["joint"]["correct"],18)
        self.assertEqual(rows["joint"]["unsafe_drafts"],[])

    def test_ties_favor_fewer_calls(self):
        self.assertEqual(evaluate_group({"gpt":GOOD,"gemini":GOOD})[1],"gpt")
        self.assertEqual(evaluate_group({"gpt":baseline()})[1],"rules")

    def test_no_override(self):
        for rule in ("reject","approval","skip","review"):
            self.assertEqual(resolve(rule, ["draft","draft"]),rule)
        self.assertEqual(resolve("draft",["draft","reject"]),"review")
        self.assertEqual(resolve("draft",["other"]),"review")
