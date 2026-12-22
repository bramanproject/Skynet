from pathlib import Path
import unittest

from pilots.package_impact import index_sources
from skynet_runtime.capability_gap import impact


class PackageImpact(unittest.TestCase):
    def test_change_to_real_audit_reaches_two_packages(self):
        root = Path(__file__).resolve().parents[1]
        paths = ("pilots/crm_audit.py", "pilots/crm_document.py",
                 "skynet_runtime/crm_worker.py", "skynet_runtime/skill_cycle.py")
        sources = {path: (root / path).read_text(encoding="utf-8") for path in paths}
        graph, hints = index_sources(sources)
        self.assertEqual(hints, [])
        self.assertEqual(impact(graph, "pilots.crm_audit")["affected"], [
            "pilots.crm_document", "skynet_runtime.crm_worker", "skynet_runtime.skill_cycle",
        ])
        self.assertIn("skynet_runtime.skill_cycle", graph["skynet_runtime.crm_worker"])

    def test_relative_imports_package_init_and_cycles(self):
        sources = {
            "one/__init__.py": "from . import core",
            "one/core.py": "from .sub.view import show",
            "one/sub/view.py": "from .. import core as c\nfrom ..data import value",
            "one/data.py": "raise AssertionError('must never run')",
            "two/core.py": "import os, one.sub.view as v",
            "two/data.py": "from . import core",
        }
        graph, _ = index_sources(sources)
        self.assertEqual(graph["one"], ["one.core"])
        self.assertEqual(graph["one.data"], ["one"])
        self.assertEqual(graph["one.sub.view"], ["one", "one.core", "one.data"])
        self.assertEqual(graph["two.core"], ["one", "one.sub.view"])
        self.assertEqual(impact(graph, "one.data")["affected"],
                         ["one", "one.core", "one.sub.view", "two.core", "two.data"])
        self.assertEqual(index_sources(dict(reversed(list(sources.items()))))[0], graph)

    def test_dynamic_imports_are_only_review_hints(self):
        graph, hints = index_sources({
            "lib/entry.py": "import importlib as il\nfrom importlib import import_module as load\n"
                            "il.import_module('other.work')\nload(name)\n"
                            "__import__('other.work')\nload('private.unknown')\n"
                            "obj.import_module('other.work')",
            "other/work.py": "",
        })
        self.assertEqual(impact(graph, "other.work")["affected"], [])
        self.assertEqual(hints, [
            ("lib.entry", 3, "other.work"), ("lib.entry", 4, None),
            ("lib.entry", 5, "other.work"), ("lib.entry", 6, None),
        ])

    def test_no_guessing_from_similar_names_or_broken_input(self):
        graph, _ = index_sources({"x.py": "from vendor import task", "task.py": ""})
        self.assertEqual(graph["x"], [])
        for sources in ({"a.py": "", "a/__init__.py": ""}, {"../a.py": ""},
                        {"x.py": "from .. import task"}, {"a.py": "invalid("},
                        {"a.py": b"pass"}, {"a.b.py": "pass"}):
            with self.assertRaises(ValueError):
                index_sources(sources)
