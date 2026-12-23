import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from skynet_runtime.config import Settings
from skynet_runtime.model_guarded import OpenAICompatibleClient
from skynet_runtime.store import Store


class GuardedToolRequestTests(unittest.TestCase):
    def test_tool_call_request_is_budget_guarded_and_preserves_messages(self):
        tmp = tempfile.TemporaryDirectory()
        store = Store(os.path.join(tmp.name, "test.sqlite3"))
        env = {
            "OPENAI_API_KEY": "test-key",
            "OPENAI_MODEL": "test-model",
            "OPENAI_DAILY_BUDGET_USD": "1",
            "OPENAI_MONTHLY_BUDGET_USD": "10",
            "OPENAI_MAX_CALLS_PER_DAY": "3",
            "OPENAI_INPUT_USD_PER_1M": "1",
            "OPENAI_OUTPUT_USD_PER_1M": "1",
        }
        try:
            with patch.dict(os.environ, env, clear=True):
                settings = Settings.from_env()
            client = OpenAICompatibleClient(settings, store)
            response_data = {
                "choices": [{"message": {
                    "role": "assistant",
                    "tool_calls": [{
                        "id": "call-1",
                        "type": "function",
                        "function": {"name": "fetch_url", "arguments": '{"url":"https://docs.example.org/"}'},
                    }],
                }}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20},
            }
            response = io.BytesIO(json.dumps(response_data).encode())
            tool_schema = [{
                "type": "function",
                "function": {
                    "name": "fetch_url",
                    "strict": True,
                    "parameters": {
                        "type": "object",
                        "properties": {"url": {"type": "string"}},
                        "required": ["url"],
                        "additionalProperties": False,
                    },
                },
            }]
            messages = [
                {"role": "user", "content": "Research"},
                {"role": "tool", "tool_call_id": "prior", "content": "bounded result"},
            ]
            with patch("urllib.request.urlopen", return_value=response) as urlopen:
                message = client.complete_messages("system", messages, tools=tool_schema)
            self.assertEqual(message["tool_calls"][0]["function"]["name"], "fetch_url")
            request = json.loads(urlopen.call_args.args[0].data.decode())
            self.assertEqual(request["messages"][-2:], messages)
            self.assertEqual(request["tools"], tool_schema)
            self.assertEqual(request["tool_choice"], "auto")
            self.assertEqual(store.usage_today()[0], 1)
            self.assertEqual(store.db.execute("SELECT COUNT(*) FROM model_reservations").fetchone()[0], 0)
        finally:
            store.close()
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
