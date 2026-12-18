import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from pilots.auction import Auction


class AuctionTest(unittest.TestCase):
    def setUp(self):
        self.now = 100
        self.lot = Auction(500000, 5000, 160, [1, 2], lambda: self.now)

    def test_authorization_before_bid(self):
        for uid in (3, True, "1"):
            with self.assertRaises(PermissionError):
                self.lot.bid("a", uid, 600000)
        self.assertIsNone(self.lot.leader)
        self.assertEqual(self.lot.deadline, 160)

    def test_custom_amount_and_minimum(self):
        self.now = 99
        for amount in (True, -1, 0, 510000.0, "600000"):
            with self.assertRaises(ValueError):
                self.lot.bid("a", 1, amount)
        self.assertEqual(self.lot.bid("a", 1, 504999).status, "too_low")
        self.assertEqual(self.lot.bid("b", 1, 506001).price, 506001)
        self.assertEqual(self.lot.deadline, 160)

    def test_extension_and_idempotency(self):
        first = self.lot.bid("a", 1, 505000)
        self.assertEqual(first.deadline, 220)
        self.now = 210
        self.assertEqual(self.lot.bid("a", 1, 505000), first)
        with self.assertRaises(ValueError):
            self.lot.bid("a", 1, 540000)
        self.assertEqual(self.lot.bid("a", 2, 509999).deadline, 220)
        self.assertEqual(self.lot.bid("b", 2, 512000).deadline, 280)
        with self.assertRaises(RuntimeError):
            self.lot.winner()
        self.now = 280
        self.assertEqual(self.lot.bid("c", 1, 540000).status, "closed")
        self.assertEqual(self.lot.winner(), 2)

    def test_equal_concurrent_bids(self):
        start = Barrier(2)
        def submit(uid):
            start.wait(timeout=3)
            return self.lot.bid("a", uid, 505000).status
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(submit, [1,2]))
        self.assertCountEqual(results, ["accepted","too_low"])
        self.now = 220
        self.assertEqual(self.lot.winner(), results.index("accepted")+1)

    def test_empty(self):
        self.now = 160
        self.assertIsNone(self.lot.winner())
