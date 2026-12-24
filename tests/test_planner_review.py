"""Audit 48. Independent structural and outcome checks for the planner join."""
import ast
import inspect
import itertools
import unittest
from unittest.mock import patch

from skynet_runtime import goal_planner as planner


def full_join(source):
    """Check the known guard shape. Unrecognised rewrites require review."""
    module = ast.parse(source)
    functions = [f for f in module.body if isinstance(f, ast.FunctionDef) and f.name == "choose"]
    if len(functions) != 1:
        return False
    expected = ast.parse(
        'key not in states and all(states.get(p) == "done" for p in steps[key])',
        mode="eval",
    ).body
    guards = [node.test for node in ast.walk(functions[0]) if isinstance(node, ast.If)
              and any(isinstance(stmt, ast.Assign) and any(
                  isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name)
                  and t.value.id == "choices" for t in stmt.targets) for stmt in node.body)]
    return len(guards) == 1 and ast.dump(guards[0]) == ast.dump(expected)


def disagreements():
    """Black-box reviewer simulator. No source, planner helpers or external calls."""
    names = ("input", "quality", "permission")
    graph = {name: () for name in names}
    graph["deliver"] = names
    errors = []
    for values in itertools.product((None, "running", "done", "held", "blocked"), repeat=3):
        states = {n: v for n, v in zip(names, values) if v is not None}
        if "held" in values or "blocked" in values:
            expected = {None}
        elif values.count("done") == 3:
            expected = {"deliver"}
        else:
            expected = set(names).difference(states) or {None}
        actual = planner.choose([planner.Goal("deliver")], graph, states, {})
        if actual not in expected:
            errors.append((values, actual))
    return errors


class PlannerReview(unittest.TestCase):
    def test_structural_review(self):
        source = inspect.getsource(planner.choose)
        self.assertTrue(full_join(source))
        self.assertFalse(full_join(source.replace("steps[key]", "steps[key][:2]")))
        self.assertFalse(full_join(source.replace("all(", "any(")))
        self.assertFalse(full_join("def choose(): pass"))

    def test_behavior_review(self):
        self.assertEqual(disagreements(), [])

    def test_simulated_partial_join_and_recovery(self):
        # Mutate only the quantifier in this process. No candidate text is executed.
        def first_two(items):
            return all(itertools.islice(items, 2))

        with patch.object(planner, "all", first_two, create=True):
            errors = disagreements()
            self.assertIn((("done", "done", "running"), "deliver"), errors)
        self.assertEqual(disagreements(), [])

    def test_one_shot_dependencies_cannot_disappear_on_replay(self):
        goals = [planner.Goal("deliver")]
        states = {"source": "running"}
        parents = iter(["source"])
        graph = {"source": (), "deliver": parents}
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "reusable"):
                planner.choose(goals, graph, states, {})
        # Recover by freezing the input before planning. Nothing was consumed.
        graph["deliver"] = tuple(parents)
        self.assertEqual(graph["deliver"], ("source",))
        self.assertIsNone(planner.choose(goals, graph, states, {}))
        self.assertEqual(planner.choose(goals, graph, {"source": "done"}, {}), "deliver")

    def test_replay_does_not_drop_a_dependency_hidden_in_a_wrapper(self):
        class Stream:
            def __init__(self):
                self.parents = iter(("source",))
            def __iter__(self):
                return self.parents

        class View(Stream, list):
            pass

        for wrapper in (Stream(), View()):
            graph = {"source": (), "deliver": wrapper}
            goals = [planner.Goal("deliver")]
            for _ in range(2):
                with self.assertRaisesRegex(ValueError, "reusable"):
                    planner.choose(goals, graph, {"source": "running"}, {})
            self.assertEqual(tuple(wrapper), ("source",))

    def test_supported_collections_are_repeatable(self):
        for factory in (tuple, list):
            graph = {"source": (), "deliver": factory(["source"])}
            goals = [planner.Goal("deliver")]
            for _ in range(2):
                self.assertIsNone(planner.choose(goals, graph, {"source": "running"}, {}))
                self.assertEqual(planner.choose(goals, graph, {"source": "done"}, {}), "deliver")
