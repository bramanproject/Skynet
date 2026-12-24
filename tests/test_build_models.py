"""No provider traffic or real account data in these tests."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from skynet_runtime import build_models as client, senior, processes
from skynet_runtime.offer_rules import specification
from skynet_runtime.store import Store


class BuildModels(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Store(Path(temp.name) / "tmp.sqlite")
        self.addCleanup(self.db.close)
        env = dict(KYNET_AUDIT_KEY="sample", SKYNET_AUDIT_MODEL="gpt-5.4",
                   SKYNET_AUDIT_DAILY_USD="0.50", SKYNET_AUDIT_MONTHLY_USD="1",
                   DEEPSEEK_API_KEY="other")
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.enterContext(patch.object(processes, "AUDIT", ""))
        self.enterContext(patch.object(senior, "USED", ""))
        self.net = self.enterContext(patch.object(client.http.client, "HTTPSConnection"))
        self.conn = self.net.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.spec = specification("CRM")
        self.rules = [[3, 0, "duplicate"], [2, 0, "email"], [12, 0, "missing"], [8, 0, "amount"]]
        self.review = dict(spec=self.spec, a=self.rules, b=self.rules[::-1])
        self.design = dict(spec=self.spec)
        self.build = dict(spec=specification("Таблицы"), focus="precision")
        self.gpt({"focus": "conflicts"})

    def gpt(self, result, **changes):
        response = dict(model="gpt-5.4-2026-03-05", status="completed",
                        usage=dict(input_tokens=35, output_tokens=18),
                        output=[dict(type="message", role="assistant",
                                     content=[dict(type="output_text", text=json.dumps(result))])])
        response.update(changes)
        self.response.read.return_value = json.dumps(response).encode()

    def ask(self, role="design", packet=None, guard=lambda: True):
        return client.call(self.db, role, self.design if packet is None else packet, guard)

    def test_design_review_legacy_key_schema_real_usage(self):
        self.assertEqual(self.ask(), ("done", {"focus": "conflicts"}))
        self.assertEqual(self.net.call_args.args[0], "api.openai.com")
        method, path, data, headers = self.conn.request.call_args.args
        self.assertEqual((method, path, headers["Authorization"]), ("POST", "/v1/responses", "Bearer sample"))
        sent = json.loads(data)
        self.assertNotIn("sample", sent["input"])
        self.assertFalse(sent["store"])
        self.assertEqual(sent["model"], "gpt-5.4")
        self.assertEqual(sent["max_output_tokens"], 1800)
        self.assertTrue(sent["text"]["format"]["strict"])
        self.assertAlmostEqual(self.db.usage_today()[1], (35 * 2.5 + 18 * 15) / 1e6)
        self.gpt(dict(choice="b", witness=10))
        self.assertEqual(self.ask("review", self.review), ("done", dict(choice="b", witness=10)))
        self.assertEqual(self.db.usage_today()[0], 2)

    def test_builder_uses_separate_provider_and_rejects_invalid_masks(self):
        def reply(rules):
            answer = dict(role="assistant", content=json.dumps({"rules":rules}))
            self.response.read.return_value = json.dumps(dict(
                model=senior.FLASH, choices=[dict(finish_reason="stop", message=answer)],
                usage=dict(prompt_tokens=120, completion_tokens=60))).encode()
            return self.ask("build", self.build)
        self.assertEqual(reply(self.rules), ("done", {"rules":self.rules}))
        self.assertEqual(self.net.call_args.args[0], "api.deepseek.com")
        _, path, raw, headers = self.conn.request.call_args.args
        self.assertEqual((path, headers["Authorization"]), ("/chat/completions", "Bearer other"))
        self.assertEqual(json.loads(raw)["model"], senior.FLASH)
        for bad in ([[2,2,"email"]], [[True,0,"amount"]], [[16,0,"duplicate"]],
                    [[1,0,"unknown"]], self.rules*4, []):
            self.assertEqual(reply(bad), ("invalid", None))

    def test_only_allowlisted_synthetic_packets(self):
        for role, data in (("design", dict(spec="private")), ("review", dict(self.review, c=1)),
                           ("review", dict(self.review, a=[[0,0,"other"]])),
                           ("build", dict(self.build, focus="forward")), ("unknown", {})):
            self.assertEqual(self.ask(role, data), ("invalid", None))
        self.net.assert_not_called()
        self.assertEqual(self.db.usage_today()[0], 0)

    def test_disabled_and_exhausted_limits(self):
        with patch.dict(os.environ, KYNET_AUDIT_KEY=""):
            self.assertEqual(self.ask(), ("off", None))
        with patch.dict(os.environ, SKYNET_AUDIT_DAILY_USD="0.00001"):
            self.assertEqual(self.ask(), ("budget", None))
        self.net.assert_not_called()

    def test_pause_while_connecting_releases_reservation(self):
        self.assertEqual(self.ask(guard=lambda:False), ("deferred",None))
        self.net.assert_not_called()
        self.conn.connect.side_effect = lambda:self.db.set_paused(True)
        self.assertEqual(self.ask(), ("deferred",None))
        self.conn.request.assert_not_called()
        self.assertEqual(self.db.usage_today()[0],0)
        self.assertEqual(self.db.db.execute("SELECT count(*) FROM model_reservations").fetchone()[0],0)

    def test_timeout_or_pause_after_send_never_retries(self):
        self.conn.getresponse.side_effect = TimeoutError
        self.assertEqual(self.ask(), ("uncertain", None))
        self.conn.request.assert_called_once()
        self.assertEqual(self.db.usage_today()[0], 1)
        self.assertTrue(0 < self.db.usage_today()[1] <= 0.13)
        self.conn.getresponse.side_effect = lambda:self.db.set_paused(True) or self.response
        self.assertEqual(self.ask(), ("uncertain", None))
        self.assertEqual(self.db.usage_today()[0],2)

    def test_known_errors_and_invalid_results(self):
        for status, code in [(401,"auth"),(404,"model"),(429,"rate"),(503,"uncertain")]:
            self.response.status = status
            self.response.read.return_value = b'{"error":{"message":"protected"}}'
            self.assertEqual(self.ask(), (code,None))
        self.assertEqual(self.db.usage_today()[0],1)
        self.response.status = 200
        self.gpt(dict(focus="coverage"), model="other")
        self.assertNotEqual(self.ask()[0],"done")
        for witness in (False, -1, 16, "4"):
            self.gpt(dict(choice="a", witness=witness))
            self.assertEqual(self.ask("review", self.review), ("invalid", None))

    def test_cap_global_reservations_and_last_stop_check(self):
        with patch.object(client, "MAX_USD", 0.00001):
            self.assertEqual(self.ask(), ("budget", None))
        rid = self.db.reserve_usage(0.499, 100, 0.50, 1)
        self.assertEqual(self.ask(), ("budget", None))
        self.db.release_usage_reservation(rid)
        self.net.assert_not_called()
        allowed = iter([True, False])
        self.assertEqual(self.ask(guard=lambda:next(allowed)), ("deferred", None))
        self.conn.request.assert_not_called()
        self.assertEqual(self.db.usage_today(), (0, 0))

    def test_missing_usage_and_invalid_json_charge_ceiling(self):
        self.gpt(dict(focus="coverage"), usage={})
        self.assertEqual(self.ask(), ("uncertain", None))
        self.response.read.return_value = b"{}" * 131073
        self.assertEqual(self.ask(), ("uncertain", None))
        self.assertEqual(self.db.usage_today()[0], 2)
        self.assertTrue(0 < self.db.usage_today()[1] <= 2 * client.MAX_USD)

    def test_duplicate_fields_and_unexpected_calls_rejected(self):
        self.gpt(dict(focus="precision"))
        data = json.loads(self.response.read.return_value)
        data["output"][0]["content"][0]["text"] = '{"focus":"precision","focus":"conflicts"}'
        self.response.read.return_value = json.dumps(data).encode()
        self.assertEqual(self.ask(), ("invalid", None))
        data["output"][0]["content"][0]["text"] = '{"focus":"precision"}'
        data["output"].append(dict(type="function_call"))
        self.response.read.return_value = json.dumps(data).encode()
        self.assertEqual(self.ask(), ("invalid", None))
