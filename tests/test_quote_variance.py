from dataclasses import replace
import unittest

from pilots.quote_variance import Estimate, Observed, compare


# Same teaching case as test_order_quote, expressed in kopecks.
PLAN = Estimate(order=12, minutes=90, available=120, price=500000,
                hourly=60000, extras=15000, fee_bps=1000)
WORK = Observed(order=12, minutes=150, hourly=60000, extras=20000,
                fee=30000, received=300000, refunded=20000)


class Variance(unittest.TestCase):
    def test_partial_receipt_and_rework_change_both_margins(self):
        result = compare(PLAN, WORK)
        self.assertEqual(result["estimate"], dict(minutes=90, spare=30, labour=90000,
                         extras=15000, fee=50000, cost=155000, proceeds=500000, net=345000))
        self.assertEqual(result["observed"], dict(minutes=150, spare=-30, labour=150000,
                         extras=20000, fee=30000, cost=200000, proceeds=280000, net=80000))
        self.assertEqual(result["delta"], dict(minutes=60, spare=-60, labour=60000,
                         extras=5000, fee=-20000, cost=45000, proceeds=-220000, net=-265000))
        self.assertNotIn("order", result["observed"])

    def test_unknown_is_neither_full_price_nor_zero(self):
        for field in ("received", "refunded", "fee", "extras", "hourly"):
            with self.subTest(field=field):
                actual = replace(WORK, **{field: None})
                result = compare(PLAN, actual)
                self.assertIsNone(result["observed"]["net"])
                self.assertIsNone(result["delta"]["net"])
                self.assertEqual(result["delta"]["minutes"], 60)
                if field in ("received", "refunded"):
                    self.assertIsNone(result["observed"]["proceeds"])
                    self.assertEqual(result["delta"]["cost"], 45000)
                else:
                    self.assertIsNone(result["observed"]["cost"])
                    self.assertEqual(result["delta"]["proceeds"], -220000)

    def test_full_refund_and_zero_receipts(self):
        for total in (0, 300000):
            result = compare(PLAN, replace(WORK, received=total, refunded=total))
            self.assertEqual(result["observed"]["net"], -200000)
            self.assertEqual(result["delta"]["net"], -545000)

    def test_round_components_before_summing(self):
        plan = replace(PLAN, minutes=1, available=0, price=105, hourly=100, extras=100)
        actual = replace(WORK, minutes=1, hourly=100, extras=100, fee=11,
                         received=105, refunded=0)
        result = compare(plan, actual)
        self.assertEqual(result["estimate"]["net"], -8)
        self.assertEqual(result["estimate"]["spare"], -1)
        self.assertEqual(set(result["delta"].values()), {0})

    def test_reject_cross_order_and_invalid_numbers(self):
        for bad in (dict(order=13), dict(minutes=False), dict(hourly=-1), dict(fee=1.5),
                    dict(refunded=300001), dict(received="0"), dict(extras=10**30)):
            with self.assertRaises(ValueError):
                compare(PLAN, replace(WORK, **bad))
        for bad in (dict(fee_bps=10001), dict(minutes=0), dict(price=0), dict(available=None)):
            with self.assertRaises(ValueError):
                compare(replace(PLAN, **bad), WORK)
