import os
import tempfile
import unittest

from skynet_runtime.store import Store


class CompanyFinanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "finance.sqlite3"))

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_pending_entries_are_not_counted_as_cash_actuals(self):
        entry_id = self.store.record_financial_entry(
            "inflow", 12500, "usd", "customer_receipt",
            "2026-12-18T10:00:00-05:00", "manual_import",
        )
        summary = self.store.financial_summary("USD")
        self.assertEqual(summary["confirmed_inflows_minor"], 0)
        self.assertEqual(summary["pending_entries"], 1)
        self.assertEqual(summary["basis"], "confirmed_entries_only")
        self.assertTrue(self.store.confirm_financial_entry(entry_id, "receipt:invoice-001"))
        summary = self.store.financial_summary("USD")
        self.assertEqual(summary["confirmed_inflows_minor"], 12500)
        self.assertEqual(summary["net_cash_minor"], 12500)
        self.assertEqual(summary["pending_entries"], 0)

    def test_confirmed_outflows_reduce_net_cash(self):
        incoming = self.store.record_financial_entry(
            "inflow", 10000, "EUR", "sales", "2026-12-18T10:00:00Z", "bank_statement"
        )
        outgoing = self.store.record_financial_entry(
            "outflow", 2500, "EUR", "hosting", "2026-12-18T11:00:00Z", "bank_statement"
        )
        self.store.confirm_financial_entry(incoming, "bank:in-1")
        self.store.confirm_financial_entry(outgoing, "bank:out-1")
        summary = self.store.financial_summary("eur")
        self.assertEqual(summary["confirmed_inflows_minor"], 10000)
        self.assertEqual(summary["confirmed_outflows_minor"], 2500)
        self.assertEqual(summary["net_cash_minor"], 7500)

    def test_voided_pending_entry_never_becomes_actual(self):
        entry_id = self.store.record_financial_entry(
            "inflow", 5000, "RUB", "pipeline_estimate",
            "2026-12-18T10:00:00+03:00", "owner_note"
        )
        self.assertTrue(self.store.void_financial_entry(entry_id, "Not received"))
        self.assertFalse(self.store.confirm_financial_entry(entry_id, "fake-evidence"))
        self.assertEqual(self.store.financial_summary("RUB")["net_cash_minor"], 0)

    def test_financial_entry_requires_valid_amount_currency_and_timezone(self):
        with self.assertRaises(ValueError):
            self.store.record_financial_entry(
                "inflow", 0, "USD", "sales", "2026-12-18T10:00:00Z", "source"
            )
        with self.assertRaises(ValueError):
            self.store.record_financial_entry(
                "inflow", 100, "US", "sales", "2026-12-18T10:00:00Z", "source"
            )
        with self.assertRaises(ValueError):
            self.store.record_financial_entry(
                "inflow", 100, "USD", "sales", "2026-12-18T10:00:00", "source"
            )

    def test_confirmation_requires_evidence_reference(self):
        entry_id = self.store.record_financial_entry(
            "outflow", 100, "USD", "fees", "2026-12-18T10:00:00Z", "owner_note"
        )
        with self.assertRaises(ValueError):
            self.store.confirm_financial_entry(entry_id, " ")
        self.assertEqual(self.store.financial_summary("USD")["net_cash_minor"], 0)


if __name__ == "__main__":
    unittest.main()
