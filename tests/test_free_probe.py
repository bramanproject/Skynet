import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from skynet_runtime.free_probe import probe
from skynet_runtime.store import Store


class Probe(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / "db"
        self.store = Store(self.path)
        self.addCleanup(self.store.close)
        self.env = dict(SKYNET_PROBE_ENABLED="1", SKYNET_PROBE_MODEL="vendor/model:free",
                        SKYNET_PROBE_PROVIDER="vendor", SKYNET_PROBE_KEY="dummy")
        mock = patch("skynet_runtime.free_probe.http.client.HTTPSConnection")
        self.http = mock.start()
        self.addCleanup(mock.stop)
        self.conn = self.http.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.reply = {"model":"vendor/model:free","usage":{"cost":0.0},
                      "choices":[{"finish_reason":"stop","message":{"role":"assistant","content":"4"}}]}
        self.encode()

    def encode(self):
        self.response.read.return_value = json.dumps(self.reply).encode()

    def test_no_implicit_opt_in(self):
        for field in self.env:
            self.assertEqual(probe(self.store, {**self.env, field:""}), "disabled")
        for model in ("vendor/paid", "openrouter/free:free", "a/b:free,c/d"):
            self.assertEqual(probe(self.store, dict(self.env, SKYNET_PROBE_MODEL=model)), "disabled")
        self.http.assert_not_called()

    def test_synthetic_only(self):
        self.assertEqual(probe(self.store,self.env), "verified_zero_cost_reply")
        self.http.assert_called_once_with("openrouter.ai", timeout=12)
        method, path, raw, headers = self.conn.request.call_args.args
        self.assertEqual((method,path), ("POST","/api/v1/chat/completions"))
        body = json.loads(raw)
        self.assertEqual(body["messages"],[{"role":"user","content":"Reply with just the digit for 2 + 2."}])
        self.assertNotIn("tools",body)
        self.assertEqual(body["provider"], {"only":["vendor"],"allow_fallbacks":False,
            "max_price":{"prompt":0,"completion":0,"request":0},"zdr":True,"data_collection":"deny"})

    def test_failure_consumes_limit_across_connections(self):
        self.conn.request.side_effect = TimeoutError()
        self.assertEqual(probe(self.store,self.env), "unverified")
        other = Store(self.path)
        self.addCleanup(other.close)
        self.assertEqual(probe(other,self.env), "daily_limit")
        self.conn.request.assert_called_once()

    def test_no_redirect(self):
        self.response.status = 307
        self.assertEqual(probe(self.store,self.env), "rejected")
        self.conn.request.assert_called_once()

    def test_reject_unverified_responses(self):
        with patch.object(self.store,"reserve_free_probe",return_value=True):
            for usage in ({}, {"cost":False}, {"cost":0.0001}, {"cost":"0"}):
                self.reply["usage"] = usage
                self.encode()
                self.assertEqual(probe(self.store,self.env),"unverified")
            self.reply["usage"] = {"cost":0}
            self.reply["model"] = "vendor/paid"
            self.encode()
            self.assertEqual(probe(self.store,self.env),"unverified")
            self.reply["model"] = self.env["SKYNET_PROBE_MODEL"]
            self.reply["choices"][0]["message"]["tool_calls"] = [{}]
            self.encode()
            self.assertEqual(probe(self.store,self.env),"unverified")
