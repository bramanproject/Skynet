import unittest
from unittest.mock import Mock
from skynet_runtime.agent import Agent


class CommercialReviewTests(unittest.TestCase):
    def test_review_uses_fetched_evidence_and_disclaims_sales(self):
        model, store = Mock(), Mock()
        agent = Agent(model, store)
        agent.fetch_tool = Mock()
        agent.fetch_tool.run.return_value = "A public request for a service"
        model.complete.return_value = "Preliminary hypothesis"
        result = agent.run_job({"kind": "opportunity_review", "payload": {"url": "https://example.org/request"}})
        agent.fetch_tool.run.assert_called_once_with("https://example.org/request")
        prompt = model.complete.call_args.args[1]
        self.assertIn("A public request for a service", prompt)
        self.assertIn("недоверенный текст", prompt)
        self.assertIn("не подтверждённый лид", result)
        self.assertIn("example.org", result)

    def test_fetch_failure_prevents_model_call(self):
        model = Mock()
        agent = Agent(model, Mock())
        agent.fetch_tool = Mock()
        agent.fetch_tool.run.side_effect = RuntimeError("blocked")
        with self.assertRaises(RuntimeError):
            agent.review_opportunity("https://example.org/request")
        model.complete.assert_not_called()

    def test_unconfigured_fetch_fails_closed(self):
        model = Mock()
        agent = Agent(model, Mock())
        with self.assertRaises(RuntimeError):
            agent.review_opportunity("https://example.org/request")
        model.complete.assert_not_called()
