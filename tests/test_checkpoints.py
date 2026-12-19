from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from pilots.browser_desk import driver, inspect_recovery
from skynet_runtime.checkpoints import Checkpoints, exercise
from skynet_runtime.invoice_worker import HEADER,run_queue


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"db"

    def test_six_simultaneous_workers_one_reservation(self):
        barrier = threading.Barrier(6)
        def reserve(_):
            with closing(Checkpoints(self.path,"demo")) as db:
                barrier.wait(timeout=5)
                return db.decide("case1","synthetic","")
        with ThreadPoolExecutor(6) as pool:
            outcomes = list(pool.map(reserve,range(6)))
        self.assertEqual(outcomes.count("write"),1)
        self.assertEqual(outcomes.count("uncertain"),5)

    def test_replay_changed_and_missing(self):
        with closing(Checkpoints(self.path,"demo")) as db:
            self.assertEqual(db.decide("case1","original",""),"write")
        with closing(Checkpoints(self.path,"demo")) as db:
            self.assertEqual(db.decide("case1","updated","updated"),"changed")
            self.assertEqual(db.decide("case1","original","incorrect"),"conflict")
            self.assertEqual(db.decide("case1","original","original"),"existing")
            self.assertEqual(db.decide("case1","original",""),"missing")
            self.assertEqual(db.totals(),{"verified":1})
        self.assertNotIn(b"original",self.path.read_bytes())

    def test_different_batches_and_input_validation(self):
        for batch in ("a","b"):
            with closing(Checkpoints(self.path,batch)) as db:
                self.assertEqual(db.decide("case1","same",""),"write")
                for key in ("../case1","case1/","other","case555"):
                    with self.assertRaises(ValueError):
                        db.decide(key,"x","")
                with self.assertRaises(ValueError):
                    db.decide("case2","x",None)

    def test_timeout_without_confirmation_never_reclicks(self):
        write = Mock(side_effect=TimeoutError)
        data = (HEADER+"\nX;kg;2;3;6").encode()
        for _ in range(2):
            with closing(Checkpoints(self.path,"demo")) as db:
                result = run_queue(["case1"],lambda k:(data,"6"),write,lambda k:"",journal=db)
                self.assertEqual(result["failed"],1)
                self.assertEqual(db.totals(),{"pending":1})
        write.assert_called_once()

    def test_daily_run(self):
        with patch("socket.socket",side_effect=AssertionError):
            for seed in range(5):
                self.assertTrue(exercise(seed))

    @unittest.skipUnless(driver() or os.getenv("RUNNER_OS")=="Linux","ChromeDriver unavailable")
    def test_separate_chrome_sessions(self):
        resumed,repeated = inspect_recovery()
        self.assertEqual(resumed,dict(checked=2,invalid=1,failed=0,existing=1))
        self.assertEqual(repeated,dict(checked=0,invalid=1,failed=0,existing=3))
