import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from skynet_runtime.agent import Agent
from skynet_runtime.store import Store


def tool_call(url, call_id="call-1", arguments=None):
    return {
        "id": call_id,
        "type": "function",
        "function": {
            "name": "fetch_url",
            "arguments": arguments if arguments is not None else json.dumps({"url": url}),
        },
    }


class FakeModel:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def complete(self, system, user):
        self.requests.append({"system": system, "user": user})
        return "No tools available."

    def complete_messages(self, system, messages, tools=None):
        self.requests.append({"system": system, "messages": list(messages), "tools": tools})
        return self.responses.pop(0)


class AgentToolLoopTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "test.sqlite3"))

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def agent(self, responses, hosts=("docs.example.org",)):
        model = FakeModel(responses)
        settings = SimpleNamespace(fetch_allowed_hosts=frozenset(hosts))
        return Agent(model, self.store, settings), model

    def test_tool_result_is_appended_and_final_answer_returned(self):
        agent, model = self.agent([
            {"tool_calls": [tool_call("https://docs.example.org/guide")]},
            {"content": "Проверенный итог."},
        ])
        with patch("skynet_runtime.safe_fetch_tool.fetch_https", return_value={
            "status": 200,
            "final_url": "https://docs.example.org/guide",
            "content_type": "text/plain",
            "text": "page content",
        }) as fetch:
            result = agent._run_tool_loop("Исследуй источник")
        self.assertEqual(result, "Проверенный итог.")
        fetch.assert_called_once()
        self.assertEqual(model.requests[1]["messages"][-1]["role"], "tool")
        self.assertEqual(model.requests[1]["messages"][-1]["tool_call_id"], "call-1")
        self.assertIn("page content", model.requests[1]["messages"][-1]["content"])
        self.assertEqual(model.requests[0]["tools"][0]["function"]["name"], "fetch_url")
        events = [r[0] for r in self.store.db.execute("SELECT event FROM events")]
        self.assertIn("model_tool_invoked", events)
        self.assertIn("model_tool_succeeded", events)

    def test_unlisted_host_never_reaches_network(self):
        agent, _ = self.agent([
            {"tool_calls": [tool_call("https://evil.example/steal")]},
            {"content": "Источник отклонён."},
        ])
        with patch("skynet_runtime.safe_fetch_tool.fetch_https") as fetch:
            self.assertEqual(agent._run_tool_loop("Проверь источник"), "Источник отклонён.")
            fetch.assert_not_called()

    def test_malformed_arguments_never_reach_network(self):
        bad = tool_call("https://docs.example.org/", arguments='{"url":"https://docs.example.org/","extra":true}')
        agent, _ = self.agent([
            {"tool_calls": [bad]},
            {"content": "Некорректный вызов отклонён."},
        ])
        with patch("skynet_runtime.safe_fetch_tool.fetch_https") as fetch:
            self.assertEqual(agent._run_tool_loop("Проверь источник"), "Некорректный вызов отклонён.")
            fetch.assert_not_called()

    def test_disabled_allowlist_does_not_expose_tools(self):
        agent, model = self.agent([{"content": "Работа без сети."}], hosts=())
        self.assertEqual(agent._run_tool_loop("Исследуй"), "No tools available.")
        self.assertEqual(len(model.requests), 1)
        self.assertNotIn("tools", model.requests[0])

    def test_more_than_two_calls_in_one_response_are_rejected_before_fetch(self):
        calls = [
            tool_call("https://docs.example.org/a", "call-1"),
            tool_call("https://docs.example.org/b", "call-2"),
            tool_call("https://docs.example.org/c", "call-3"),
        ]
        agent, _ = self.agent([{"tool_calls": calls}])
        with patch("skynet_runtime.safe_fetch_tool.fetch_https") as fetch:
            with self.assertRaisesRegex(RuntimeError, "per-job limit"):
                agent._run_tool_loop("Исследуй три страницы")
            fetch.assert_not_called()

    def test_two_call_limit_applies_across_model_rounds(self):
        agent, _ = self.agent([
            {"tool_calls": [
                tool_call("https://docs.example.org/a", "call-1"),
                tool_call("https://docs.example.org/b", "call-2"),
            ]},
            {"tool_calls": [tool_call("https://docs.example.org/c", "call-3")]},
        ])
        with patch("skynet_runtime.safe_fetch_tool.fetch_https", return_value={
            "status": 200, "final_url": "https://docs.example.org/a",
            "content_type": "text/plain", "text": "ok",
        }) as fetch:
            with self.assertRaisesRegex(RuntimeError, "per-job limit"):
                agent._run_tool_loop("Исследуй")
            self.assertEqual(fetch.call_count, 2)

    def test_tool_result_is_truncated_before_returning_to_model(self):
        agent, model = self.agent([
            {"tool_calls": [tool_call("https://docs.example.org/large")]},
            {"content": "Готово."},
        ])
        with patch("skynet_runtime.safe_fetch_tool.fetch_https", return_value={
            "status": 200, "final_url": "https://docs.example.org/large",
            "content_type": "text/plain", "text": "x" * 30000,
        }):
            self.assertEqual(agent._run_tool_loop("Собери данные"), "Готово.")
        tool_result = model.requests[1]["messages"][-1]["content"]
        self.assertEqual(len(tool_result), 12000)

    def test_missing_tool_call_id_fails_before_network(self):
        malformed = tool_call("https://docs.example.org/")
        malformed.pop("id")
        agent, _ = self.agent([{"tool_calls": [malformed]}])
        with patch("skynet_runtime.safe_fetch_tool.fetch_https") as fetch:
            with self.assertRaisesRegex(RuntimeError, "call ID"):
                agent._run_tool_loop("Проверь")
            fetch.assert_not_called()

    def test_non_object_assistant_response_is_rejected(self):
        agent, _ = self.agent(["not-an-object"])
        with self.assertRaisesRegex(RuntimeError, "malformed assistant"):
            agent._run_tool_loop("Проверь")

    def test_malformed_function_payload_never_reaches_network(self):
        malformed = tool_call("https://docs.example.org/")
        malformed["function"] = ["not", "an", "object"]
        agent, _ = self.agent([
            {"tool_calls": [malformed]},
            {"content": "Некорректный вызов отклонён."},
        ])
        with patch("skynet_runtime.safe_fetch_tool.fetch_https") as fetch:
            self.assertEqual(agent._run_tool_loop("Проверь"), "Некорректный вызов отклонён.")
            fetch.assert_not_called()

    def test_url_over_limit_never_reaches_network(self):
        agent, _ = self.agent([
            {"tool_calls": [tool_call("https://docs.example.org/" + "a" * 2050)]},
            {"content": "Слишком длинный URL отклонён."},
        ])
        with patch("skynet_runtime.safe_fetch_tool.fetch_https") as fetch:
            self.assertEqual(agent._run_tool_loop("Проверь"), "Слишком длинный URL отклонён.")
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
