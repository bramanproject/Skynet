"""Audits 5, 9 and 43. Plan regression checks across two Python snapshots."""
import ast

from .package_impact import _imports, _module, index_sources


def _snapshot(files):
    if type(files) is not dict:
        raise ValueError("Expected a source snapshot")
    graph, hints = index_sources(files)
    paths = {_module(path)[0]: path for path in files}
    # unittest discover -s tests adds tests/ as a second import root.
    # Keep both possible targets on collisions. Relative imports already
    # have a fixed package and were resolved by index_sources.
    for name, path in paths.items():
        if path.startswith("tests/"):
            nodes = ast.walk(ast.parse(files[path]))
            absolute = (node for node in nodes
                        if not (isinstance(node, ast.ImportFrom) and node.level))
            siblings = {"tests." + key for key in _imports(absolute, ())}
            graph[name].extend((siblings & graph.keys()) - {name})

    tests = {}
    for name in graph:
        path = paths[name]
        if not (path.startswith("tests/") and path.rsplit("/", 1)[-1].startswith("test_")):
            continue
        seen = set()
        pending = [name]
        while pending:
            current = pending.pop()
            if current not in seen:
                seen.add(current)
                pending.extend(graph[current])
        tests[path] = {paths[item] for item in seen}
    return tests, tuple((paths[name], line) for name, line, _ in hints)


def plan(before, after, *, waiting=()):
    """Group affected files per test, including former import paths.

    Supply comparable snapshots of the same tree. A removed test is review
    evidence, never a runnable check. No code is loaded or invoked.
    """
    old, old_dynamic = _snapshot(before)
    new, new_dynamic = _snapshot(after)
    changed = {path for path in before.keys() | after.keys()
               if before.get(path) != after.get(path)}
    checks = {}
    lost = {}
    for test in sorted(old.keys() | new.keys()):
        previous = old.get(test, set())
        current = new.get(test, set())
        impact = (previous | current) & changed
        if test in new and impact:
            checks[test] = tuple(sorted(impact))
        missing = previous - current - {test}
        if missing:
            lost[test] = tuple(sorted(missing))

    if (type(waiting) not in (list, tuple) or len(waiting) > len(checks)
            or any(type(test) is not str or test not in checks for test in waiting)
            or len(set(waiting)) != len(waiting)):
        raise ValueError("Expected distinct affected tests")
    linked = set().union(*new.values())
    return {
        "checks": checks,
        "ready": tuple(test for test in checks if test not in waiting),
        "waiting": tuple(sorted(waiting)),
        "removed_tests": tuple(sorted(old.keys() - new.keys())),
        "lost_links": lost,
        "unlinked": tuple(sorted((changed & after.keys()) - linked)),
        "dynamic_review": {"before": old_dynamic, "after": new_dynamic},
    }
