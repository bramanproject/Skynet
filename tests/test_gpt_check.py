import json
import unittest
from unittest.mock import patch

from pilots.gpt_check import run, MODEL, EXPECTED, estimate


class CloudTest(unittest.TestCase):
    def setUp(self):
        http = patch("pilots.gpt_check.http.client.HTTPSConnection")
        self.conn = http.start().return_value
        self.addCleanup(http.stop)
        self.env = {"CLOUD_PILOT_KEY":"dummy","SKYNET_CLOUD_PILOT":"approved-single-test"}
        self.response = self.conn.getresponse.return_value
        self.response.status = 200

    def reply(self, answers, model=MODEL):
        self.response.read.return_value = json.dumps(dict(model=model,
            usage=dict(prompt_tokens=1000,completion_tokens=500),
            choices=[dict(finish_reason="stop",message=dict(role="assistant",content=json.dumps(answers)))])).encode()
        return run(self.env)

    def test_no_implicit_use(self):
        for key in self.env:
            self.assertEqual(run({key:self.env[key]}),{"status":"disabled"})
        self.conn.request.assert_not_called()

    def test_response_and_price(self):
        self.assertEqual(self.reply(EXPECTED)["passed"],6)
        self.assertEqual(str(estimate(10000,3000)),"0.3416")
        self.conn.request.assert_called_once()
        payload = json.loads(self.conn.request.call_args.args[2])
        self.assertNotIn("tools",payload)
        self.assertNotIn("dummy",str(payload))
        self.assertEqual(len(payload["messages"]),1)

    def test_does_not_trust_model(self):
        self.assertEqual(self.reply(dict(EXPECTED,c="draft",f=False))["failed"],["c","f"])
        self.assertEqual(self.reply(EXPECTED,"unexpected")["status"],"unverified")
        self.assertEqual(self.reply(dict(EXPECTED,secret="hidden")),{"status":"unverified"})

    def test_no_redirect_or_retry(self):
        self.response.status = 307
        self.assertEqual(run(self.env)["status"],"rejected")
        self.conn.request.assert_called_once()
