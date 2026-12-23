import json
import sqlite3
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from skynet_runtime import finance_snapshot as finance


class FinanceTests(unittest.TestCase):
    def setUp(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE usage(provider TEXT, input_tokens INTEGER, output_tokens INTEGER, estimated_usd REAL)")
        db.executemany("INSERT INTO usage VALUES(?,?,?,?)", [
            ("deepseek-pilot", 200, 2, .000063), ("deepseek-pilot", 100, 8, .00004),
            ("deepseek-pilot", 0, 0, .01), ("openai-compatible", 20000, 20, .5)])
        self.store = SimpleNamespace(_db_lock=threading.Lock(), db=db,
                                     now=lambda: "2026-12-20T10:00:00+00:00", is_paused=lambda: False)
        self.settings = SimpleNamespace(telegram_allowed_user_ids=(7,))

    def test_snapshot_keeps_cost_separate_from_unsettled_reservations(self):
        with patch.object(finance, "current_usd", return_value=2.34):
            snapshot = json.loads(finance.report(self.store, self.settings, 7))
        self.assertEqual(dict(source="skynet-usage-v1", provider="deepseek", period="lifetime",
                              currency="USD", balance=2.34, asOf=self.store.now(),
                              inTokens=300, outTokens=10, spent=.000103, reserved=1), snapshot)
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM usage").fetchone()[0], 4)

    def test_no_account_request_for_non_owner_or_paused_service(self):
        with patch.object(finance, "current_usd") as request:
            finance.report(self.store, self.settings, 8)
            self.settings.telegram_allowed_user_ids = (7, 8)
            finance.report(self.store, self.settings, 7)
            self.settings.telegram_allowed_user_ids = (7,)
            self.store.is_paused = lambda: True
            finance.report(self.store, self.settings, 7)
            request.assert_not_called()

    def test_missing_balance_is_not_zero_or_exception_text(self):
        with patch.object(finance, "current_usd", side_effect=RuntimeError("do not display")):
            result = finance.report(self.store, self.settings, 7)
        self.assertIsNone(json.loads(result)["balance"])
        self.assertNotIn("do not display", result)
        self.assertEqual(json.loads(result)["inTokens"], 300)
