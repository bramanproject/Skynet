from datetime import timedelta
from unittest import TestCase
from unittest.mock import patch
import test_sales
from test_sales import NOW, row
from skynet_runtime import sales


class Quote(TestCase):
    setUp = test_sales.SalesTests.setUp
    put = test_sales.SalesTests.put
    args = "calc 12 90 120 5000 600 150 10"

    def quote(self, arg=None, now=NOW, owner=42):
        return sales.panel(self.db,self.s,owner,arg or self.args,now)

    def test_live_private_card_no_dispatch_or_booking(self):
        self.put()
        before = self.db.db.total_changes
        with patch("socket.socket",side_effect=AssertionError):
            result = self.quote()
            for expected in ("CRM", "Запас 30 мин", "900.00", "500.00", "1550.00", "3450.00", "неизвестна"):
                self.assertIn(expected,result)
            self.assertNotIn("https:",result)
            self.assertNotIn("job.html",result)
            with self.assertRaises(PermissionError):
                self.quote(owner=99)
        self.assertEqual(self.db.db.total_changes,before)
        self.assertIsNone(self.db.next_job())
        self.assertIsNone(self.db.claim_notification())

    def test_expiry_rejection_and_no_history_inference(self):
        self.put(votes={"42":{"12":["CRM",-1]}})
        self.assertIn("недоступна",self.quote())
        self.assertIn("недоступна",self.quote(now=NOW+timedelta(hours=1),owner=43))
        self.assertIn("неизвестна",self.quote(owner=43))
        self.put(cards={"12":dict(row(12),expires=int(NOW.timestamp()))})
        self.assertIn("недоступна",self.quote())

    def test_negative_margin_short_time_and_rounding(self):
        self.put()
        result = self.quote("calc 12 1 0 1.05 1 1 10")
        for expected in ("Не хватает 1 мин", "0.11", "0.02","Убыток 0.08"):
            self.assertIn(expected,result)
        self.assertIn("Запас 0 мин",self.quote("calc 12 1 1 1,05 0 0 100"))
        with patch.object(sales,"sample",side_effect=ValueError):
            self.assertIn("не прошёл",self.quote())

    def test_input_contract(self):
        self.put()
        for args in ("calc","calc 12 0 120 200 1 1 1","calc 12 1 0 -1 1 2 3",
                     "calc 12 1 2 5 6 7 101","calc 12 1 2 NaN 1 1 1",self.args+" text"):
            self.assertIn("/sales calc",self.quote(args))

    def test_private_telegram_dispatch_is_read_only(self):
        self.put()
        bot = test_sales.TelegramBot(self.s,self.db)
        bot.send = test_sales.Mock()
        with patch("skynet_runtime.sales.datetime") as clock, patch("socket.socket",side_effect=AssertionError):
            clock.now.return_value=NOW
            bot._handle({"message":{"text":"/sales "+self.args,"message_id":1,
                "chat":{"id":42,"type":"private"},"from":{"id":42}}})
        bot.send.assert_called_once()
        self.assertIn("3450.00",bot.send.call_args.args[1])
        self.assertIsNone(self.db.next_job())
        self.assertIsNone(self.db.claim_notification())

    def test_ambiguous_or_blocked_source(self):
        self.put(blocked=True)
        self.assertIn("недоступна",self.quote())
        self.put()
        self.put("dev")
        self.assertIn("недоступна",self.quote())
