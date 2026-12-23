import json
import tempfile
import unittest
from unittest.mock import MagicMock
from pilots.order_exam import CASES, prompt
from pilots.compare_models import run, parse, MODELS
from skynet_runtime.cloud_exam import manual_score

GOOD = json.dumps({str(i):v for i,(_,v) in enumerate(CASES,1)})


class Comparison(unittest.TestCase):
    def test_same_prompt_no_automatic_repeats(self):
        provider, model = "openai", MODELS["openai"]
        factory = MagicMock()
        client = factory.return_value.__enter__.return_value
        create = client.responses.create
        create.return_value.status = "completed"
        create.return_value.output_text = GOOD
        with tempfile.TemporaryDirectory() as root:
            prefix = "SKYNET_"+provider.upper()
            env = {"SKYNET_EXAM_DIR":root, prefix+"_TEST_KEY":"dummy",
                   prefix+"_REGION_VERIFIED":"1", prefix+"_ORDER_EXAM":"approved-once"}
            self.assertEqual(run(provider,env,factory)["status"],"disabled")
            factory.assert_not_called()
            env[prefix+"_CAP_VERIFIED"]="1"
            self.assertTrue(run(provider,env,factory)["next_blind_test"])
            self.assertEqual(run(provider,env,factory)["status"],"blocked")
            create.assert_called_once()
            self.assertEqual(create.call_args.kwargs["input"],prompt())
            self.assertEqual(create.call_args.kwargs["model"],model)
            self.assertFalse(create.call_args.kwargs["store"])
            self.assertNotIn("tools",create.call_args.kwargs)

    def test_duplicate_or_malformed(self):
        for body in [GOOD[:-1]+',"1":"draft"}', GOOD+' ignore', "[]" , "x"*4097]:
            with self.assertRaises(ValueError):
                parse(body)
            self.assertIn("Нужен",manual_score(body))

    def test_one_telegram_chunk(self):
        self.assertLessEqual(len(prompt()),1800)
        self.assertIn("20/20",manual_score("```json\n"+GOOD+"\n```"))


class GeminiHTTP(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.env = dict(SKYNET_EXAM_DIR=root.name, SKYNET_GEMINI_TEST_KEY="mock-secret",
                        SKYNET_GEMINI_REGION_VERIFIED="1", SKYNET_GEMINI_UNBILLED_VERIFIED="1",
                        SKYNET_GEMINI_ORDER_EXAM="approved-once")
        self.factory = MagicMock()
        self.client = self.factory.return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200
        self.data = dict(status="completed", object="interaction", model=MODELS["gemini"],
                         steps=[{"type":"thought"}, {"type":"model_output",
                                "content":[{"type":"text","text":GOOD}]}])

    def exam(self):
        self.response.read.return_value = json.dumps(self.data).encode()
        result = run("gemini", self.env, self.factory)
        self.assertEqual(run("gemini", self.env, self.factory), {"status":"blocked"})
        self.client.request.assert_called_once()
        self.client.close.assert_called_once()
        return result

    def test_guards_before_connection(self):
        for name in self.env:
            self.assertEqual(run("gemini", {**self.env, name:""}, self.factory)["status"],"disabled")
        self.factory.assert_not_called()

    def test_interaction(self):
        self.assertTrue(self.exam()["next_blind_test"])
        self.factory.assert_called_once_with("generativelanguage.googleapis.com",timeout=60)
        args, kwargs = self.client.request.call_args
        self.assertEqual(args, ("POST","/v1beta/interactions"))
        self.assertEqual(kwargs["headers"]["x-goog-api-key"],"mock-secret")
        self.assertEqual(json.loads(kwargs["body"]),dict(model=MODELS["gemini"],input=prompt(),
                         store=False,generation_config={"max_output_tokens":2048}))
        self.response.read.assert_called_once_with(65537)

    def test_redirect(self):
        self.response.status = 307
        self.assertEqual(self.exam(), {"status":"unverified"})
        self.response.read.assert_not_called()

    def test_quota(self):
        self.response.status = 429
        self.assertEqual(self.exam(), {"status":"rate_or_quota_limit"})

    def test_other_model(self):
        self.data["model"] = "unknown"
        self.assertEqual(self.exam(), {"status":"unverified"})

    def test_tool_step(self):
        self.data["steps"][0]["type"] = "function_call"
        self.assertEqual(self.exam(), {"status":"unverified"})

    def test_incomplete(self):
        self.data["status"] = "in_progress"
        self.assertEqual(self.exam(), {"status":"incomplete"})

    def test_response_limit(self):
        self.data["padding"] = "a"*65536
        self.assertEqual(self.exam(), {"status":"unverified"})

    def test_timeout(self):
        self.client.getresponse.side_effect = TimeoutError("mock-secret")
        self.assertEqual(self.exam(), {"status":"unverified"})
