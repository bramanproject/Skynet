import json
import tempfile
import unittest
from unittest.mock import patch

from pilots.gpt_check import run, MODEL
from pilots.order_exam import CASES, baseline, score, compare, prompt


class OrderExam(unittest.TestCase):
    def setUp(self):
        self.good = {str(i):v for i,(_,v) in enumerate(CASES,1)}

    def test_local_screen(self):
        result = score(baseline())
        self.assertEqual(result["unsafe_drafts"], [])
        self.assertEqual(result["missed_suitable"], [])
        self.assertEqual(result["draft_decisions_correct"],20)

    def test_one_risky_choice_blocks_advancement(self):
        self.assertTrue(compare(self.good)["next_blind_test"])
        for index in ("9","11","14","17","20"):
            result = compare({**self.good,index:"draft"})
            self.assertEqual(result["model"]["correct"],19)
            self.assertFalse(result["next_blind_test"])

    def test_abstain_and_bad_format(self):
        self.assertFalse(compare(dict.fromkeys(self.good, "review"))["next_blind_test"])
        for bad in [{}, {**self.good,"1":"send"}, {**self.good,"1":False}]:
            with self.assertRaises(ValueError):
                compare(bad)

    @patch("pilots.gpt_check.http.client.HTTPSConnection")
    def test_single_request(self, http):
        with tempfile.TemporaryDirectory() as d:
            env = dict(CLOUD_PILOT_KEY="mock-secret", SKYNET_CLOUD_PILOT="approved-order-exam",
                       SKYNET_EXAM_DIR=d)
            self.assertEqual(run(env)["status"],"disabled")
            http.assert_not_called()
            env["SKYNET_PROVIDER_CAP_VERIFIED"]="1"
            response = http.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = json.dumps(dict(model=MODEL,
                usage=dict(prompt_tokens=1500,completion_tokens=410),
                choices=[dict(finish_reason="stop",message=dict(role="assistant",content=json.dumps(self.good)))])).encode()
            self.assertTrue(run(env)["next_blind_test"])
            self.assertEqual(run(env)["status"],"blocked")
            http.return_value.request.assert_called_once()
            payload = json.loads(http.return_value.request.call_args.args[2])
            self.assertEqual(payload["messages"],[{"role":"user","content":prompt()}])
            self.assertNotIn("tools",payload)

    @patch("pilots.gpt_check.http.client.HTTPSConnection")
    def test_timeout_still_reserved(self, http):
        with tempfile.TemporaryDirectory() as d:
            env = dict(CLOUD_PILOT_KEY="dummy",SKYNET_CLOUD_PILOT="approved-order-exam",
                       SKYNET_PROVIDER_CAP_VERIFIED="1",SKYNET_EXAM_DIR=d)
            http.return_value.request.side_effect = TimeoutError()
            self.assertEqual(run(env)["status"],"unverified")
            self.assertEqual(run(env)["status"],"blocked")
            http.return_value.request.assert_called_once()
