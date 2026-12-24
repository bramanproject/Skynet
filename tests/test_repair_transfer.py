"""Development only. All input modules are text. Nothing generated runs here."""
from concurrent.futures import CancelledError
from dataclasses import replace
from pathlib import Path
import unittest

from pilots.repair_transfer import propose, verify


BASE = "e" * 40
DONOR = "pilots/first.py"
PRIOR = """def start(db):
    with db:
        db.execute("INSERT INTO jobs VALUES(1)")


def end(db):
    with db:
        db.execute("UPDATE jobs SET state=0")
"""
GUARD = """def require_idle(db):
    if db.in_transaction:
        raise ValueError("busy")


"""
FIXED = GUARD + PRIOR.replace("    with db:", "    require_idle(db)\n    with db:")
TARGET = "pilots/extra.py"
WRITER = '''"module"
from __future__ import annotations

def close(conn, key):
    """Take no ownership of the caller's transaction."""
    with conn:
        return conn.execute("DELETE FROM data WHERE id=?", (key,))

def count(conn):
    with conn:
        return conn.execute("SELECT count(*) FROM data")
'''
TEST = "tests/test_extra.py"


class Transfer(unittest.TestCase):
    def setUp(self):
        self.files = {DONOR: FIXED, TARGET: WRITER, TEST: "from pilots import extra"}

    def propose(self, **kwargs):
        return propose(BASE, DONOR, PRIOR, self.files, **kwargs)

    def test_uses_examples_not_function_names_and_replays_without_writes(self):
        before = self.files.copy()
        proposal, = self.propose()
        self.assertEqual(self.files, before)
        self.assertEqual(proposal.functions, ("close",))
        self.assertEqual(proposal.tests, (TEST,))
        self.assertEqual(proposal.path, TARGET)
        self.assertIn("+from .first import require_idle", proposal.patch)
        self.assertIn("+    require_idle(conn)", proposal.patch)
        self.assertEqual(verify(proposal, BASE, DONOR, PRIOR, before), proposal.patch)
        self.assertEqual(self.propose(), (proposal,))

    def test_updated_source_tests_or_revision_retire_previous_result(self):
        proposal, = self.propose()
        for p, rev, files in [
                (replace(proposal, patch=proposal.patch + "more"), BASE, self.files),
                (proposal, "a"*40, self.files),
                (proposal, BASE, {**self.files, TARGET: WRITER + "\n"}),
                (proposal, BASE, {**self.files, TEST: self.files[TEST] + "\n"})]:
            with self.assertRaises(ValueError):
                verify(p, rev, DONOR, PRIOR, files)

    def test_does_not_guess_from_inconsistent_or_unrelated_examples(self):
        for broken in [FIXED.replace("require_idle(db)", "other(db)", 1),
                       FIXED.replace("require_idle(db)\n    with", "with", 1),
                       FIXED.replace("state=0", "state=42"), FIXED+"wrong = 3\n",
                       "@other\n"+FIXED, FIXED.replace("raise", "yield"),
                       FIXED.replace("def require_idle(db)", "def require_idle(db, other)")]:
            self.files[DONOR] = broken
            with self.assertRaises(ValueError):
                self.propose()

    def test_no_action_without_tests_and_no_new_circular_import(self):
        self.files[TEST] = "import unrelated"
        self.assertFalse(self.propose())
        self.files[TEST] = "from pilots import extra"
        self.files["pilots/middle.py"] = "from .extra import close"
        chain = "from . import middle\n"
        self.files[DONOR] = chain + FIXED
        self.assertFalse(propose(BASE, DONOR, chain+PRIOR, self.files))

    def test_decline_shadows_wildcards_and_nested_or_non_sql_commands(self):
        for text in ["from .other import require_idle\n"+WRITER,
                     "from .other import *\n"+WRITER,
                     WRITER.replace("conn, key", "conn, require_idle"),
                     WRITER.replace("DELETE FROM", "HELP"),
                     WRITER.replace("return conn.execute", "def later(): return conn.execute"),
                     WRITER.replace("with conn:", "conn = other\n    with conn:")]:
            self.files[TARGET] = text
            self.assertFalse(self.propose())

    def test_guarded_methods_and_repeat_after_partial_repair(self):
        fixed = "from .first import require_idle\n"+FIXED[len(GUARD):]
        self.files[TARGET] = fixed
        self.assertEqual(self.propose(), ())
        self.files[TARGET] = fixed.replace("    require_idle(db)\n", "", 1)
        item, = self.propose()
        self.assertEqual(item.functions, ("start",))
        self.assertNotIn("+from", item.patch)

    def test_cancellation_discards_whole_batch(self):
        for moment in (1, 3, 5):
            calls = iter(range(1, 8))
            with self.assertRaises(CancelledError):
                self.propose(cancelled=lambda: next(calls) >= moment)
        self.assertEqual(len(self.propose()), 1)

    def test_current_review_modules_and_one_missing_guard(self):
        # CI regression only. The original trial used the two historical Git trees.
        root = Path(__file__).resolve().parents[1]
        donor = "pilots/blind_critique.py"
        target = "pilots/planner_review.py"
        files = {p: (root / p).read_text(encoding="utf-8")
                 for p in [donor, target, "tests/test_blind_planner.py"]}
        fixed = files[donor]
        prior = (fixed[:fixed.index("def _check_connection(")] + fixed[fixed.index("def begin("):])
        prior = prior.replace("    _check_connection(db)\n", "")
        self.assertEqual(propose(BASE, donor, prior, files), ())
        for pos, name in enumerate(("begin", "stop", "finish"), start=1):
            pieces = files[target].split("    _check_connection(db)\n")
            self.assertEqual(len(pieces), 4)
            pieces[pos-1:pos+1] = [pieces[pos-1]+pieces[pos]]
            broken = {**files, target: "    _check_connection(db)\n".join(pieces)}
            item, = propose(BASE, donor, prior, broken)
            self.assertEqual(item.functions, (name,))
            self.assertEqual(item.tests, ("tests/test_blind_planner.py",))

    def test_dml_and_deferred_statements(self):
        for sql in ("-- note\\nDELETE FROM items", "/* flags */ REPLACE INTO flags VALUES (?)",
                    "WITH src(k) AS (SELECT ?) INSERT INTO t SELECT k FROM src"):
            self.files[TARGET] = WRITER.replace("DELETE FROM data WHERE id=?", sql)
            self.assertEqual(self.propose()[0].functions, ("close",))
        self.files[TARGET] = WRITER.replace("conn.execute", "conn.executemany")
        self.assertTrue(self.propose())
        for text in (WRITER.replace("DELETE FROM data WHERE id=?", "WITH a AS (SELECT ?) SELECT * FROM a"),
                     WRITER.replace("return conn.execute", "return (conn.execute")
                     .replace("(key,))", "(key,)) for key in [])").split("def count")[0],
                     WRITER.replace("    with conn:", "    if conn.in_transaction:\n"
                                    "        raise ValueError('other message')\n    with conn:")):
            self.files[TARGET] = text
            self.assertEqual(self.propose(), ())

    def test_non_guard_change_is_not_a_lesson(self):
        self.files[DONOR] = FIXED.replace(GUARD, "def require_idle(db):\n    print(db)\n")
        with self.assertRaises(ValueError):
            self.propose()

    def test_mixed_protection_with_package_import_or_alias(self):
        for module in ("pilots.first", ".first"):
            for alias in ("", " as idle"):
                local = "idle" if alias else "require_idle"
                source = f"from {module} import require_idle{alias}\n" + PRIOR
                self.files[TARGET] = source.replace("    with db:", f"    {local}(db)\n    with db:", 1)
                item, = self.propose()
                self.assertEqual(item.functions, ("end",))
                self.assertIn(f"+    {local}(db)", item.patch)
                self.assertNotIn("+from", item.patch)
