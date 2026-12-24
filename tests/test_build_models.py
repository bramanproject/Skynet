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
        env = dict(KYNET_AUDIT_KEY="sample", SKYNET_AUDIT_MODEL=senior.MODEL,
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
        self.lead = dict(spec=self.spec)
        self.decision = dict(command="priority", probe=3)
        self.gpt(self.decision)

    def gpt(self, result, **changes):
        response = dict(model=senior.MODEL+"-2026-03-05", status="completed",
                        usage=dict(input_tokens=35, output_tokens=18),
                        output=[dict(type="message", role="assistant",
                                     content=[dict(type="output_text", text=json.dumps(result))])])
        response.update(changes)
        self.response.read.return_value = json.dumps(response).encode()

    def ask(self, role="lead", packet=None, guard=lambda: True):
        return client.call(self.db, role, self.lead if packet is None else packet, guard)

    def test_lead_review_legacy_key_schema_real_usage(self):
        self.assertEqual(self.ask(), ("done", self.decision))
        self.assertEqual(self.net.call_args.args[0], "api.openai.com")
        method, path, data, headers = self.conn.request.call_args.args
        self.assertEqual((method, path, headers["Authorization"]), ("POST", "/v1/responses", "Bearer sample"))
        sent = json.loads(data)
        self.assertNotIn("sample", sent["input"])
        self.assertFalse(sent["store"])
        self.assertEqual(sent["model"], "gpt-6.3-astra")
        self.assertEqual(sent["max_output_tokens"], 1800)
        self.assertTrue(sent["text"]["format"]["strict"])
        self.assertAlmostEqual(self.db.usage_today()[1], (35 * 10 + 18 * 40) / 1e6)
        self.gpt(dict(choice="b", witness=3))
        self.assertEqual(self.ask("review", self.review), ("done", dict(choice="b", witness=3)))
        self.assertEqual(self.db.usage_today()[0], 2)

    def test_no_other_models_or_legacy_roles(self):
        for model in ("", "gpt-5.4", senior.FLASH):
            with patch.dict(os.environ, SKYNET_AUDIT_MODEL=model):
                self.assertEqual(self.ask(), ("off", None))
        for role in ("design", "build", "flash_review"):
            self.assertEqual(self.ask(role), ("invalid", None))
        with patch.dict(os.environ, KYNET_AUDIT_KEY=""):
            self.assertEqual(self.ask(), ("off", None))
        self.net.assert_not_called()

    def test_only_allowlisted_synthetic_packets(self):
        for role, data in (("lead", dict(spec="private")), ("review", dict(self.review, c=1)),
                           ("review", dict(self.review, a=[[0,0,"other"]])),
                           ("lead", dict(self.lead, focus="forward")), ("unknown", {})):
            self.assertEqual(self.ask(role, data), ("invalid", None))
        for bad in ([[2,2,"email"]], [[True,0,"amount"]], [[16,0,"duplicate"]],
                    [[1,0,"unknown"]], self.rules*4, self.rules):
            self.assertEqual(self.ask("review",dict(self.review, b=bad)), ("invalid", None))
        self.net.assert_not_called()
        self.assertEqual(self.db.usage_today()[0], 0)

    def test_command_and_probe_are_strictly_typed(self):
        for command in ("priority","examples","hold"):
            for probe in (3,12,2,8):
                decision = dict(command=command, probe=probe)
                self.gpt(decision)
                self.assertEqual(self.ask(), ("done", decision))
        for bad in (dict(command="priority"), dict(command="skip",probe=3),
                    dict(command="priority",probe=3.0), dict(command="hold",probe=True),
                    dict(command="priority",probe=4), dict(command="priority",probe="3"),
                    dict(command="examples",probe=2,code="x"), dict(focus="conflicts")):
            self.gpt(bad)
            self.assertEqual(self.ask(), ("invalid", None))

    def test_dispatch_only_offered_algorithms_and_hold(self):
        for invalid in ([], ["hold"], ["delivery"]*2, "dispatch", [True], ["private"], [{}]):
            self.assertEqual(self.ask("dispatch",dict(options=invalid)), ("invalid", None))
        self.assertEqual(self.ask("dispatch",dict(options=["cadence"],extra=1)), ("invalid", None))
        self.net.assert_not_called()
        packet = dict(options=["prospects","delivery","dispatch"])
        for action in (*packet["options"], "hold"):
            self.gpt(dict(command=action))
            self.assertEqual(self.ask("dispatch",packet), ("done",dict(command=action)))
        sent = json.loads(self.conn.request.call_args.args[2])
        self.assertEqual(json.loads(sent["input"]), packet)
        schema = sent["text"]["format"]["schema"]
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(schema["properties"]["command"]["enum"], packet["options"]+["hold"])
        for bad in (dict(command="cadence"), dict(command="hold",task="private"), dict(command=True)):
            self.gpt(bad)
            self.assertEqual(self.ask("dispatch",packet), ("invalid", None))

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
        self.gpt(self.decision, model="other")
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
        self.gpt(self.decision, usage={})
        self.assertEqual(self.ask(), ("uncertain", None))
        self.response.read.return_value = b"{}" * 131073
        self.assertEqual(self.ask(), ("uncertain", None))
        self.assertEqual(self.db.usage_today()[0], 2)
        self.assertTrue(0 < self.db.usage_today()[1] <= 2 * client.MAX_USD)

    def test_duplicate_fields_and_unexpected_calls_rejected(self):
        self.gpt(self.decision)
        data = json.loads(self.response.read.return_value)
        data["output"][0]["content"][0]["text"] = '{"command":"priority","command":"examples","probe":3}'
        self.response.read.return_value = json.dumps(data).encode()
        self.assertEqual(self.ask(), ("invalid", None))
        data["output"][0]["content"][0]["text"] = '{"command":"priority","probe":3}'
        data["output"].append(dict(type="function_call"))
        self.response.read.return_value = json.dumps(data).encode()
        self.assertEqual(self.ask(), ("invalid", None))

    def test_independent_review_uses_only_synthetic_observation(self):
        verdict = dict(choice="a", witness=3)
        self.gpt(verdict)
        self.assertEqual(self.ask("review", self.review), ("done", verdict))
        self.net.assert_called_once_with("api.openai.com", timeout=90)
        _, path, data, headers = self.conn.request.call_args.args
        self.assertEqual((path, headers["Authorization"]), ("/v1/responses", "Bearer sample"))
        sent = json.loads(data)
        self.assertEqual(sent["model"], senior.MODEL)
        observation = json.loads(sent["input"])
        self.assertEqual(set(observation), {"case_id","facts","findings"})
        self.assertEqual(observation["case_id"], 3)
        self.assertEqual(observation["findings"],
                         {"a":"Repeated email address","b":"Malformed email address"})
        self.assertIn("witness", sent["instructions"])
        self.assertEqual(self.ask("review", dict(self.review, author="x")), ("invalid",None))
        self.conn.request.assert_called_once()

    def test_malformed_verdict_never_passes(self):
        for verdict in (dict(choice="a", witness=True), dict(choice="a", witness=16),
                        dict(choice="a", witness="3"), dict(choice="a"), dict(choice="z", witness=3),
                        dict(choice="a", witness=3, extra="comment"), dict(rules=self.rules)):
            self.gpt(verdict)
            self.assertEqual(self.ask("review", self.review), ("invalid", None))

    def test_malformed_or_message_only_auth_errors_disclose_no_payload(self):
        self.response.status = 401
        for marker, expected in (("Incorrect API key provided", "invalid_api_key"),
                                 ("IP not authorized", "ip_not_authorized"),
                                 ("Missing bearer", "missing_api_key"),
                                 ("opaque", "other")):
            self.response.read.return_value = json.dumps(dict(
                error=dict(message=marker + " private-data-with-key"))).encode()
            with self.assertLogs("skynet", level="INFO") as logs:
                self.assertEqual(self.ask(), ("auth", None))
            output = " ".join(logs.output)
            self.assertIn("reason=" + expected, output)
            self.assertNotIn("private-data", output)
        self.response.read.return_value = b"not json"
        self.assertEqual(self.ask(), ("auth", None))
        self.assertEqual(self.db.usage_today(), (0,0))

    def test_credential_replacement_during_request_cannot_authorize(self):
        with patch.dict(os.environ, SKYNET_AUDIT_KEY="canonical"):
            def rotate():
                os.environ["SKYNET_AUDIT_KEY"]="replacement"
                return self.response
            self.conn.getresponse.side_effect = rotate
            self.assertEqual(self.ask(), ("uncertain",None))
            self.assertEqual(self.conn.request.call_args.args[3]["Authorization"], "Bearer canonical")
        self.assertEqual(self.db.usage_today()[0], 1)
        self.assertEqual(senior.USED,"")

    def test_only_allowlisted_error_diagnostics(self):
        for status, reason, expected in [(401,"invalid_api_key","auth"),
                                         (403,"unsupported_country_region_territory","auth"),
                                         (403,"insufficient_permissions","auth"),
                                         (404,"model_not_found","model"), (403,"opaque-text","auth")]:
            self.response.status = status
            self.response.read.return_value = json.dumps(dict(
                error=dict(code=reason, message="confidential-message"))).encode()
            with self.assertLogs("skynet", level="INFO") as logs:
                self.assertEqual(self.ask(), (expected, None))
            output = " ".join(logs.output)
            self.assertIn("http=" + str(status), output)
            self.assertIn("reason=" + (reason if reason != "opaque-text" else "other"), output)
            for private in ("confidential-message", "opaque-text", "sample", "Bearer "):
                self.assertNotIn(private, output)

    def test_wrong_observation_id_is_not_a_witness(self):
        self.gpt(dict(choice="a", witness=12))
        self.assertEqual(self.ask("review",self.review),("invalid",None))

    def test_blind_example_swaps_only_outputs(self):
        for topic,mask,wrong in [("CRM",3,"email"),("Таблицы",12,"amount")]:
            good=client.offer_rules.synthesize(topic)
            bad=[[mask,mask ^ 15,wrong]] + good
            self.assertEqual(client.offer_rules.evaluate(topic,bad),15)
            left=client._example(topic,dict(a=good,b=bad))
            right=client._example(topic,dict(a=bad,b=good))
            self.assertEqual(left["case_id"],mask)
            self.assertEqual(left["facts"],right["facts"])
            self.assertEqual(left["findings"]["a"],right["findings"]["b"])
            self.assertNotEqual(left["findings"]["a"],right["findings"]["a"])
            with self.assertRaises(ValueError):
                client._example(topic,dict(a=good,b=good))

    def test_copy_paste_wrappers_and_multiple_tokens(self):
        with patch.dict(os.environ,KYNET_AUDIT_KEY='"Bearer sample"'):
            self.assertEqual(self.ask()[0],"done")
        self.assertEqual(self.conn.request.call_args.args[3]["Authorization"],"Bearer sample")
        with patch.dict(os.environ,KYNET_AUDIT_KEY="one two"):
            self.assertEqual(self.ask(),("auth",None))
        self.conn.request.assert_called_once()
