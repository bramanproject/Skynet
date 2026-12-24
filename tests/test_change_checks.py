from pathlib import Path
import unittest

from pilots.change_checks import plan
from pilots.package_impact import index_sources


class ChangeChecks(unittest.TestCase):
    def test_removed_crm_module_still_needs_its_existing_test(self):
        root = Path(__file__).resolve().parents[1]
        module, test = "pilots/deal_history.py", "tests/test_deal_history.py"
        before = {path: (root / path).read_text(encoding="utf-8")
                  for path in (module, test, "pilots/opportunity_fit.py")}
        after = dict(before)
        del after[module]
        graph, _ = index_sources(after)
        self.assertNotIn("pilots.deal_history", graph["tests.test_deal_history"])
        result = plan(before, after)
        self.assertEqual(result["ready"], (test,))
        self.assertEqual(result["checks"], {test: (module,)})
        self.assertEqual(result["lost_links"], {test: (module,)})

    def test_a_held_check_does_not_hide_an_independent_one(self):
        one, two = "tests/test_one.py", "tests/unit/test_two.py"
        before = {"a.py": "import b", "b.py": "import a", "c.py": "",
                  one: "import a, c", two: "import c", "tests/test_other.py": ""}
        after = dict(before, **{"b.py": "import a\nvalue=1", "c.py": "value=2"})
        result = plan(before, after, waiting=[one])
        self.assertEqual(result["checks"], {one: ("b.py", "c.py"), two: ("c.py",)})
        self.assertEqual(result["ready"], (two,))
        self.assertEqual(result["waiting"], (one,))
        self.assertEqual(result["unlinked"], ())
        self.assertEqual(plan(after, after)["checks"], {})

    def test_deleted_test_is_not_runnable_and_new_code_can_be_unlinked(self):
        test = "tests/test_old.py"
        before = {test: "import old", "old.py": ""}
        after = {"old.py": "pass", "new.py": "raise AssertionError('must never run')"}
        result = plan(before, after)
        self.assertEqual(result["ready"], ())
        self.assertEqual(result["removed_tests"], (test,))
        self.assertEqual(result["lost_links"], {test: ("old.py",)})
        self.assertEqual(result["unlinked"], ("new.py", "old.py"))

    def test_dynamic_calls_require_review_and_do_not_create_test_edges(self):
        test = "tests/test_added.py"
        result = plan({}, {test: "__import__('core')", "core.py": "pass"})
        self.assertEqual(result["checks"], {test: (test,)})
        self.assertEqual(result["dynamic_review"], {"before": (), "after": ((test, 1),)})
        self.assertEqual(result["unlinked"], ("core.py",))

    def test_discovery_import_in_existing_browser_tests(self):
        root = Path(__file__).resolve().parents[1]
        helper, consumer = "tests/test_release_form.py", "tests/test_release_tabs.py"
        before = {path: (root / path).read_text(encoding="utf-8")
                  for path in (helper, consumer)}
        after = dict(before)
        after[helper] += "\n"
        self.assertEqual(plan(before, after)["checks"][consumer], (helper,))

    def test_short_import_does_not_match_an_unrelated_package(self):
        helper, consumer = "tests/test_helper.py", "tests/test_use.py"
        before = {helper: "", consumer: "from vendor.test_helper import item"}
        self.assertEqual(plan(before, dict(before, **{helper: "pass"}))["ready"], (helper,))

    def test_discovery_follows_helpers_without_scheduling_them_as_tests(self):
        test = "tests/test_run.py"
        before = {test: "from helper import f", "tests/helper.py": "from core import f",
                  "core.py": "def f(): return 0",
                  "tests/test_other.py": "from vendor.helper import f"}
        after = {**before, "core.py": "raise AssertionError('never execute')"}
        result = plan(before, after)
        self.assertEqual(result["checks"], {test: ("core.py",)})
        self.assertEqual(result["unlinked"], ())
        del after["tests/helper.py"]
        result = plan(before, after)
        self.assertEqual(result["lost_links"], {test: ("core.py", "tests/helper.py")})
        self.assertEqual(result["checks"], result["lost_links"])
        self.assertEqual(result["removed_tests"], ())

    def test_discovery_follows_package_and_helper_chain_with_shadowing(self):
        test = "tests/test_run.py"
        before = {test: "import support.bridge as bridge", "tests/support/__init__.py": "",
                  "tests/support/bridge.py": "import helper", "tests/helper.py": "",
                  "helper.py": "", "tests/test_independent.py": "from . import other"}
        # Both roots are possible under different import orders.
        changes = {"tests/helper.py": "pass", "helper.py": "pass",
                   "tests/support/__init__.py": "pass"}
        self.assertEqual(plan(before, {**before, **changes})["checks"],
                         {test: tuple(sorted(changes))})

    def test_package_relative_import_does_not_gain_an_extra_tests_prefix(self):
        helper = "tests/tests/helper.py"
        before = {"tests/test_run.py": "from .helper import f", helper: ""}
        self.assertEqual(plan(before, {**before, helper: "pass"})["ready"], ())

    def test_refuse_unknown_waits_or_broken_snapshots(self):
        for bad in (["x.py"], [None], ["tests/test_a.py"] * 2, "tests/test_a.py"):
            with self.assertRaises(ValueError):
                plan({}, {"tests/test_a.py": ""}, waiting=bad)
        for bad in (None, {"../x.py": ""}, {"x.py": "def ("}):
            with self.assertRaises(ValueError):
                plan(bad, {})
