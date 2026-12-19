import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from pilots.invoice_review import SAMPLE, SAMPLE_RANGES, demo, extract, normalize, reconcile
from skynet_runtime.store import Store
from skynet_runtime.telegram import TelegramBot


class InvoiceTests(unittest.TestCase):
    def test_synthetic_findings(self):
        result = reconcile(SAMPLE.encode(),"57 650,00",SAMPLE_RANGES)
        self.assertEqual(result["records"],5)
        self.assertEqual([r["flags"] for r in result["review"]],[["range"],["math"],["repeat"],["repeat"]])
        self.assertEqual(result["total_status"],"mismatch")
        self.assertIn("Итог по указанным суммам не сходится",demo())
        self.assertNotIn("A001",str(result))
        self.assertNotIn("57000",str(result))

    def test_independent_total_and_unit_check(self):
        raw = b"sku;unit;qty;price;amount\nA;kg;1;500;490"
        result = reconcile(raw,"490",{("A","g"):("1","2")})
        self.assertEqual(result["total_status"],"matches")
        self.assertEqual(result["review"],[{"line":1,"flags":["math","unknown"]}])

    def test_source_and_rounding(self):
        raw = "sku;unit;qty;price;amount\n A ;KG;0,125;10,20;1,28".encode()
        row, = extract(raw)
        self.assertEqual(normalize(row)[:2],("A","kg"))
        self.assertEqual(row["qty"],"0,125")
        self.assertEqual(row["sku"]," A ")
        result = reconcile(raw,"1.28",{("A","kg"):("10.20","10.20")})
        self.assertEqual(result,dict(records=1,review=[],total_status="matches"))

    def test_unknown_total_and_invalid_ranges(self):
        raw = b"sku;unit;qty;price;amount\nA;g;3;1;=999"
        result = reconcile(raw,"3",{})
        self.assertEqual(result["total_status"],"unknown")
        self.assertIn("field",result["review"][0]["flags"])
        self.assertNotIn("999",str(result))
        for value in ["+2","2e3","1.1.1","10 00","NaN","1.005"]:
            with self.assertRaises(ValueError):
                reconcile(raw,value,{})
        with self.assertRaises(ValueError):
            reconcile(raw,"3",{("A","g"):("110","10")})

    def test_bounds(self):
        for raw in [b"",b"x"*1048577,b"x\0",b"sku;unit;qty;price;amount\n",
                    b"sku;unit;qty;price;amount\n"+501*b"a;b;1;2;2\n"]:
            with self.assertRaises(ValueError):
                extract(raw)

    def test_demo_private_no_job(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp)/"audit.db")
            try:
                bot = TelegramBot(SimpleNamespace(telegram_bot_token="test",telegram_allowed_user_ids={42},
                                                 funded_model_ready=False),store)
                bot.send = Mock()
                def send(text,owner):
                    bot._handle({"message":{"text":text,"message_id":5,"from":{"id":owner},
                                            "chat":{"id":owner,"type":"private"}}})
                send("/invoice",9)
                bot.send.assert_not_called()
                send("проверка счёта",42)
                bot.send.assert_called_once_with(42,demo())
                send("/invoice private",42)
                self.assertNotIn("private",bot.send.call_args.args[1])
                self.assertIsNone(store.next_job())
            finally:
                store.close()
