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
        for provider, model in MODELS.items():
            factory = MagicMock()
            client = factory.return_value.__enter__.return_value
            create = (client.responses if provider=="openai" else client.interactions).create
            create.return_value.status = "completed"
            create.return_value.output_text = GOOD
            with tempfile.TemporaryDirectory() as root:
                prefix = "SKYNET_"+provider.upper()
                env = {"SKYNET_EXAM_DIR":root, prefix+"_TEST_KEY":"dummy",
                       prefix+"_REGION_VERIFIED":"1", prefix+"_ORDER_EXAM":"approved-once"}
                self.assertEqual(run(provider,env,factory)["status"],"disabled")
                factory.assert_not_called()
                env[prefix+("_CAP_VERIFIED" if provider=="openai" else "_UNBILLED_VERIFIED")]="1"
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
