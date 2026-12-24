from concurrent.futures import CancelledError
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pilots.csv_workbook import workbook
from pilots.project_files import ProjectFiles
from pilots.project_table import check_table
from skynet_runtime.acceptance_cases import UNKNOWN, examples

APPROVED = dict(headers=UNKNOWN.headers, email=UNKNOWN.headers[2], amount=UNKNOWN.headers[1])


class TableTrial(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.grants = {("a", "one"): {"read", "create"}, ("b", "two"): {"read", "create"}}
        for project in ("one", "two"):
            (self.root / project).mkdir(mode=0o700)
        self.store = ProjectFiles(self.root, self.grants)
        self.raw, self.expected = next(examples(UNKNOWN))
        self.key = ("a", "one", "trial.csv")
        self.store.create(*self.key, self.raw)

    def test_two_formats_reopen_and_reconcile_without_disclosure(self):
        for name, source in (("trial.csv", self.raw), ("trial.xlsx", workbook(
                self.raw.decode(), list(reversed(UNKNOWN.headers)), delimiter=","))):
            key = ("a", "one", name)
            self.store.create(*key, source)
            with self.assertRaises(PermissionError):
                check_table(self.store, "b", "one", name, **APPROVED)
            for expected in (True, False):
                result = check_table(ProjectFiles(self.root, self.grants), *key, **APPROVED)
                self.assertEqual(result, dict(created=expected, records=len(self.expected.splitlines())-1))
            self.assertEqual(self.store.read(*key), source)
            report = self.store.read("a", "one", name + ".checks.csv")
            self.assertEqual(report, self.expected.encode())
            self.assertNotIn(b"@", report)
        self.assertFalse(list((self.root / "two").iterdir()))

    def test_cancel_drift_conflict_and_unknown_book(self):
        with self.assertRaises(CancelledError):
            check_table(self.store, *self.key, cancelled=iter([False, False, True]).__next__, **APPROVED)
        with self.assertRaises(ValueError):
            check_table(self.store, *self.key, **dict(APPROVED, email="unknown"))
        self.store.create("a", "one", "foreign.xlsx", b"not a sheet")
        with self.assertRaises(ValueError):
            check_table(self.store, "a", "one", "foreign.xlsx", **APPROVED)
        self.assertFalse(list((self.root / "one").glob("*.checks.csv")))
        report = ("a", "one", "trial.csv.checks.csv")
        self.store.create(*report, b"previous")
        with self.assertRaises(FileExistsError):
            check_table(self.store, *self.key, **APPROVED)
        self.assertEqual(self.store.read(*report), b"previous")

    def test_reject_changed_source_and_lost_readback(self):
        with patch.object(self.store, "read", side_effect=[self.raw, b"changed"]):
            with self.assertRaisesRegex(ValueError, "changed"):
                check_table(self.store, *self.key, **APPROVED)
        self.assertFalse(list((self.root / "one").glob("*.checks.csv")))
        with patch.object(self.store, "read", side_effect=[self.raw, self.raw, b"damaged"]):
            with self.assertRaisesRegex(ValueError, "Unverified"):
                check_table(self.store, *self.key, **APPROVED)
        self.assertFalse(check_table(self.store, *self.key, **APPROVED)["created"])

    def test_delimiter_inside_approved_column_name(self):
        columns = ["Имя, адрес", "Итого"]
        text = "Имя, адрес;Итого\na@example.test;12"
        for name, source in (("order.csv", text.encode()), ("order.xlsx", workbook(text, columns))):
            self.store.create("a", "one", name, source)
            result = check_table(self.store, "a", "one", name, headers=columns,
                                 email=columns[0], amount=columns[1])
            self.assertEqual(result, dict(created=True, records=1))
            self.assertEqual(self.store.read("a", "one", name + ".checks.csv"), b"record;checks\n1;ok\n")

    def test_explicit_data_sheet_cannot_duplicate_an_implicit_local_report(self):
        key = (*self.key[:2], "trial.xlsx")
        source = workbook(self.raw.decode(), UNKNOWN.headers, delimiter=",")
        self.store.create(*key, source)
        self.assertTrue(check_table(self.store, *key, **APPROVED)["created"])
        explicit = check_table(self.store, *key, sheet="Data", **APPROVED)
        self.assertFalse(explicit["created"])
        self.assertEqual(explicit["output"], "trial.xlsx.checks.csv")
        self.assertEqual(len(list((self.root / "one").glob("*.checks.csv"))), 1)
