from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from pilots import browser_exam as exam


class BrowserExam(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "exam.sqlite"
        self.sha = "a"*40
        self.call(exam.start)

    def call(self, operation, *args):
        with closing(sqlite3.connect(self.db)) as db:
            return operation(db, self.sha, *args)

    def test_all_denominators_failures_and_exact_replay(self):
        def exercise(case, note):
            if case == "isolation":
                raise RuntimeError("private body")
            if case == "crm":
                note("repeat")
                return False
            return True

        with patch.object(exam, "_exercise", side_effect=exercise) as run:
            result = self.call(exam.run)
            self.assertEqual(self.call(exam.run), result)
            self.assertEqual(run.call_count, 10)
        self.assertEqual([r["case"] for r in result], list(exam.CASES))
        self.assertEqual([r["case"] for r in result if r["state"]=="failed"], ["crm","isolation"])
        self.assertEqual(result[0]["repeats"], 1)
        self.assertNotIn("private", str(result))
        self.call(exam.cancel)
        self.assertEqual(result, self.call(exam.report))

    def test_corrupt_counters_can_neither_run_nor_escape_in_report(self):
        with closing(sqlite3.connect(self.db)) as db, patch.object(exam, "_exercise") as run:
            for invalid in ("private", -1, 2.5, 1):
                db.execute("UPDATE browser_cases SET repeat=? WHERE name='crm'", (invalid,))
                db.commit()
                with self.assertRaisesRegex(ValueError, "Damaged"):
                    exam.report(db, self.sha)
                with self.assertRaisesRegex(ValueError, "Damaged"):
                    exam.run(db, self.sha)
            run.assert_not_called()

    def test_crash_retains_claim_no_replay_after_restart(self):
        def crash(_, note):
            note("handoff")
            raise KeyboardInterrupt
        with patch.object(exam, "_exercise", side_effect=crash), self.assertRaises(KeyboardInterrupt):
            self.call(exam.run)
        with self.assertRaisesRegex(ValueError, "uncertain"):
            self.call(exam.run)
        self.assertTrue(self.call(exam.retire, "crm"))
        self.assertFalse(self.call(exam.retire, "crm"))
        with patch.object(exam, "_exercise", return_value=True) as run:
            rows = self.call(exam.run)
            self.assertEqual(run.call_count, 9)
        self.assertEqual((rows[0]["state"], rows[0]["handoffs"]), ("interrupted", 1))

    def test_cancel_and_concurrent_restart(self):
        def attempt(_):
            with self.assertRaisesRegex(ValueError, "uncertain"):
                self.call(exam.run)
        def exercise(case, note):
            with ThreadPoolExecutor(4) as pool:
                list(pool.map(attempt, range(8)))
            self.call(exam.cancel)
            return True
        with patch.object(exam, "_exercise", side_effect=exercise):
            rows = self.call(exam.run)
        self.assertEqual([r["state"] for r in rows], ["passed"]+["cancelled"]*9)

    def test_wrong_revision_or_lost_row_never_regenerates_a_case(self):
        with self.assertRaises(sqlite3.OperationalError):
            self.call(exam.start)
        with closing(sqlite3.connect(self.db)) as db:
            with self.assertRaises(ValueError):
                exam.run(db, "b"*40)
            db.execute("DELETE FROM browser_cases WHERE name='crm'")
            db.commit()
        with self.assertRaises(ValueError):
            self.call(exam.run)

    @unittest.skipUnless(exam.desk.driver() or os.getenv("RUNNER_OS") == "Linux",
                         "ChromeDriver unavailable")
    def test_ten_local_chrome_scenarios(self):
        sha = os.environ.get("GITHUB_SHA", self.sha)
        with closing(sqlite3.connect(self.db.with_name("chrome.sqlite"))) as db:
            exam.start(db, sha)
            results = exam.run(db, sha)
            self.assertEqual(exam.run(db, sha), results)
        for row in results:
            print("BrowserExam", row["case"], row["state"], row["handoffs"],
                  row["repeats"], row["restarts"], flush=True)
        self.assertEqual(len(results), 10)
        for row in results:
            with self.subTest(case=row["case"]):
                self.assertEqual(row["state"], "passed")
                self.assertEqual(row["handoffs"], int(row["case"]=="handoff"))
                self.assertEqual(row["repeats"], int(row["case"] in ("invoices","recovery")))
                self.assertEqual(row["restarts"], int(row["case"]=="recovery"))

    def test_unverified_browser_prerequisite_reopens_exam(self):
        from skynet_runtime import audit
        evidence = {n:"ok" for n in range(21,31)}
        self.assertIn(30, audit.consistent(evidence))
        for n in range(21,30):
            missing = dict(evidence)
            del missing[n]
            self.assertNotIn(30, audit.consistent(missing))
