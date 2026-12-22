import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from skynet_runtime.store import Store


class Guard(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = temp.name+"/money.db"
        self.db = Store(self.path)
        self.addCleanup(self.db.close)

    def reserve(self, cost, lane="fast", db=None):
        return (db or self.db).reserve_usage(cost, 100, 90, 90, lane=lane)

    def test_both_lanes_and_uncertain_charge(self):
        rid = self.reserve(.15,"expert")
        self.assertIsNotNone(rid)
        self.db.complete_usage_reservation(rid,"review",0,0,.15,uncertain=True)
        self.assertIsNone(self.reserve(.000001,"expert"))
        self.assertIsNotNone(self.reserve(.35))
        self.assertIsNone(self.reserve(.000001))

    def test_last_day_and_rollover(self):
        for i in range(1,31):
            with patch.object(self.db,"today",return_value=f"2026-12-{i:02}"):
                self.assertTrue(self.reserve(.35))
                self.assertTrue(self.reserve(.15,"expert"))
        with patch.object(self.db,"today",return_value="2026-12-31"):
            self.assertIsNone(self.reserve(.000001))
        with patch.object(self.db,"today",return_value="2027-01-01"):
            self.assertTrue(self.reserve(.15,"expert"))

    def test_two_connections_and_release(self):
        other = Store(self.path)
        self.addCleanup(other.close)
        with ThreadPoolExecutor(2) as pool:
            ids = list(pool.map(lambda db:self.reserve(.10,"expert",db), [self.db,other]))
        self.assertEqual(ids.count(None),1)
        self.db.release_usage_reservation(next(filter(bool,ids)))
        self.assertTrue(self.reserve(.15,"expert"))

    def test_stricter_settings_and_shared_usage(self):
        self.assertIsNone(self.db.reserve_usage(.02,20,.01,1,lane="fast"))
        self.db.add_usage("previous",0,0,.34)
        self.assertIsNone(self.reserve(.010001))
        self.assertTrue(self.reserve(.01))
        self.assertIsNone(self.reserve(.150001,"expert"))
