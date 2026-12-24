"""Live use of a bounded rule program. No model calls, contacts or real leads."""
from datetime import datetime, timezone
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from skynet_runtime import offer_rules as rules, sales, work_probe


class OfferRules(unittest.TestCase):
    def test_all_masks_and_priorities(self):
        expected = {
            "CRM": ["generic","generic","email","duplicate"] * 2
                   + ["amount","amount","email","duplicate","missing","missing","email","duplicate"],
            "Таблицы": ["generic","generic","email","duplicate"] * 2 + ["amount"] * 4 + ["missing"] * 4,
        }
        for topic, labels in expected.items():
            with self.subTest(topic=topic):
                self.assertEqual(rules.cases(topic), list(enumerate(labels)))
                self.assertEqual(rules.evaluate(topic, []), 4)
                program = rules.synthesize(topic)
                self.assertEqual(rules.validate(topic, program), program)
                self.assertEqual(rules.evaluate(topic, program), 16)
                self.assertEqual([rules.dispatch(topic, program, i) for i in range(16)], labels)
                self.assertTrue(rules.specification(topic).isascii())
                self.assertEqual(program, rules.synthesize(topic))

    def test_first_match_forbidden_and_copy(self):
        raw = [[2,1,"email"],[3,0,"duplicate"],[0,0,"generic"]]
        p = rules.validate("CRM", raw)
        raw[0][0] = 0
        self.assertEqual(rules.dispatch("CRM", p, 2), "email")
        self.assertEqual(rules.dispatch("CRM", p, 3), "duplicate")
        self.assertEqual(rules.dispatch("CRM", p, 0), "generic")
        self.assertLess(rules.evaluate("CRM", [[0,0,"email"]]+p), rules.evaluate("CRM",p))

    def test_invalid_program_or_mask(self):
        for program in (None, "abort", {}, [0], [(1,0,"email")], [[True,0,"email"]],
                        [[2,-1,"email"]], [[0,16,"generic"]], [[1,1,"email"]], [[1,0,{}]],
                        [[0,0,"__import__"]], [[0,0,"send"]], [[0,0,"email"]]*13):
            with self.subTest(program=program), self.assertRaises(ValueError):
                rules.validate("CRM",program)
        for mask in (-1,16,True,"3",1.0):
            with self.assertRaises(ValueError):
                rules.dispatch("CRM",[],mask)
        for action in (rules.cases,rules.specification,rules.synthesize):
            with self.assertRaises(ValueError):
                action("API")


class LivePanel(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026,12,24,tzinfo=timezone.utc)
        self.store = Mock()
        self.store.is_paused.return_value = False
        self.store.financial_summary.return_value = {"confirmed_inflows_minor":0}
        self.store.probe_status.return_value = None
        self.settings = SimpleNamespace(telegram_allowed_user_ids={42}, director_trial=False)
        self.builder = SimpleNamespace(active_program=Mock())
        self.active = self.builder.active_program

    def show(self, topic="CRM", n="12", signals=None, arg=""):
        row = dict(url="https://example.test", topics=[topic], probe=signals)
        offer = sales.prepare(n,row,"example")
        self.store.sales_snapshot.return_value = dict(version=sales.VERSION,day="2026-12-24",
                                                     offers=[offer],samples={topic:"example"})
        with patch.dict("sys.modules", {"skynet_runtime.self_build":self.builder}), \
                patch.object(sales,"candidates",return_value=[(n,row)]), \
                patch("socket.socket", side_effect=AssertionError):
            return sales.panel(self.store,self.settings,42,arg,self.now)

    def test_local_criteria_for_live_drafts_only(self):
        self.active.side_effect = lambda store,topic: rules.synthesize(topic)
        ru = self.show(signals=work_probe.signals("найти дубли email"))
        self.assertIn("Критерий приёмки",ru)
        self.assertIn("повтор",ru)
        self.assertIn("Linevia",ru)
        self.active.assert_called_once_with(self.store,"CRM")
        en = self.show("Таблицы","d3",work_probe.signals("missing amount"))
        self.assertIn("Acceptance check",en)
        self.assertIn("zero",en)
        self.assertIn("synthetic CSV rows",en)
        self.assertIn("Hello!",en)
        self.store.save_sales.assert_not_called()
        self.store.enqueue.assert_not_called()
        self.active.reset_mock()
        self.show(arg="demo")
        self.show(arg="13")
        self.show(topic="API", signals=["email"])
        self.settings.director_trial = True
        self.store.desk_result.return_value = {"status":"done","result":"[CHECK_FAILED] rejected"}
        self.show(signals=["email"])
        self.active.assert_not_called()

    def test_no_fallback_on_unverified_disabled_or_unknown(self):
        flags = ["duplicate","email"]
        self.active.return_value = None
        normal = self.show(signals=flags)
        self.assertNotIn("Критерий приёмки",normal)
        for p in (None, [], [[0,0,"duplicate"]], [[0,0,"fake"]], rules.synthesize("Таблицы")):
            self.active.return_value = p
            self.assertEqual(self.show(signals=flags), normal)
        self.active.return_value = rules.synthesize("CRM")
        for untrusted in (["duplicate"],["missing"],["email","execute"], [None], "email", None):
            self.assertEqual(self.show(signals=untrusted),normal)
        self.active.side_effect = RuntimeError("sensitive text")
        self.assertEqual(self.show(signals=flags),normal)
        self.active.side_effect = None
        self.store.is_paused.return_value = True
        self.assertNotIn("Критерий приёмки",self.show(signals=flags))
