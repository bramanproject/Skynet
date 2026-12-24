"""Offline proposals for a recurring defect in SQLite review functions.

Inputs are Python text from trusted local snapshots, never imported here.
The controller selects a reviewed example, checks the real Git revision and
runs independent tests on a disposable checkout. No writes or execution.
"""
import ast
from concurrent.futures import CancelledError
from copy import deepcopy
from dataclasses import dataclass
from difflib import unified_diff
from hashlib import sha256
import json
import re

from .change_checks import plan
from .package_impact import index_sources


@dataclass(frozen=True)
class Proposal:
    revision: str
    inputs: str
    path: str
    functions: tuple
    tests: tuple
    patch: str


def _body(fn):
    return fn.body[1:] if ast.get_docstring(fn, clean=False) is not None else fn.body


def _dml(sql):
    """Recognize leading comments and simple CTEs without evaluating SQL."""
    statement = sql.lstrip()
    while statement.startswith(("/*", "--")):
        _, sep, statement = statement.partition("*/" if statement.startswith("/*") else "\n")
        if not sep:
            return False
        statement = statement.lstrip()
    # A narrow CTE grammar: accept only simple, unquoted SELECT bodies.
    # Nested, quoted or dynamic expressions need a separate review.
    if re.match(r"WITH\s", statement, re.I):
        body = re.match(
            r"WITH\s+\w+\s*(?:\([\w,\s]+\)\s*)?AS\s*"
            r"\(\s*SELECT\s+[\w\s?.,*=<>:]+\)\s*", statement, re.I)
        if not body:
            return False
        statement = statement[body.end():]
    return bool(re.match(r"(INSERT|UPDATE|DELETE|REPLACE)\s", statement, re.I))


def _writes(stmt, name):
    if not isinstance(stmt, ast.With) or len(stmt.items) != 1:
        return False
    obj = stmt.items[0].context_expr
    if not isinstance(obj, ast.Name) or obj.id != name:
        return False
    pending = stmt.body.copy()
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.GeneratorExp, ast.ClassDef)):
            continue
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("execute", "executemany") and isinstance(node.func.value, ast.Name)
                and node.func.value.id == name and node.args
                and isinstance(node.args[0], ast.Constant) and type(node.args[0].value) is str
                and _dml(node.args[0].value)):
            return True
        pending.extend(ast.iter_child_nodes(node))
    return False


def _writers(tree):
    """Only top-level functions directly owning a context on their first argument."""
    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef) or fn.decorator_list:
            continue
        args = fn.args.posonlyargs + fn.args.args
        if not args:
            continue
        name = args[0].arg
        if any(_writes(stmt, name) for stmt in fn.body):
            yield fn, name


def _functions(tree):
    functions = [f for f in tree.body if isinstance(f, ast.FunctionDef)]
    result = {f.name: f for f in functions}
    if len(result) != len(functions):
        raise ValueError("Ambiguous function")
    return result


def _lesson(previous, reviewed):
    """Infer one added entry check from at least two matching edits."""
    old, new = ast.parse(previous), ast.parse(reviewed)
    before, after = _functions(old), _functions(new)
    added = after.keys() - before.keys()
    if len(added) != 1 or not before.keys() <= after.keys():
        raise ValueError("Expected one new helper")
    helper, = added
    guard = after[helper]
    args = guard.args
    if (guard.decorator_list or len(args.posonlyargs + args.args) != 1
            or args.vararg or args.kwarg or args.kwonlyargs or args.defaults
            or any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in ast.walk(guard))):
        raise ValueError("Unsupported guard signature")
    body = _body(guard)
    parameter = (args.posonlyargs + args.args)[0].arg
    if (len(body) != 1 or not _rejection(body[0])
            or not any(isinstance(n, ast.Attribute) and n.attr == "in_transaction"
                       and isinstance(n.value, ast.Name) and n.value.id == parameter
                       for n in ast.walk(body[0].test))):
        raise ValueError("Expected a reviewed idle-connection precondition")
    writers = {f.name: arg for f, arg in _writers(old)}
    count = 0
    for key, first in before.items():
        second = after[key]
        if ast.dump(first) == ast.dump(second):
            continue
        if key not in writers or not _body(second):
            raise ValueError("Unrelated edit")
        entry = _body(second)[0]
        expected = ast.parse(f"{helper}({writers[key]})").body[0]
        if ast.dump(entry) != ast.dump(expected):
            raise ValueError("Inconsistent check")
        second.body.remove(entry)
        if ast.dump(first) != ast.dump(second):
            raise ValueError("More than one edit")
        count += 1
    if count < 2:
        raise ValueError("Insufficient examples")
    new.body.remove(guard)
    sqlite_import = ast.dump(ast.parse("import sqlite3").body[0])
    if not any(ast.dump(stmt) == sqlite_import for stmt in old.body):
        new.body = [stmt for stmt in new.body if ast.dump(stmt) != sqlite_import]
    if ast.dump(old) != ast.dump(new):
        raise ValueError("Unrelated module edit")
    return guard


def _rejection(node):
    if (not isinstance(node, ast.If) or node.orelse or len(node.body) != 1
            or not isinstance(node.body[0], ast.Raise)):
        return False
    error = node.body[0].exc
    return (isinstance(error, ast.Call) and isinstance(error.func, ast.Name)
            and error.func.id == "ValueError")


def _inline(guard, entry, arg):
    """Recognize a matching inlined precondition even with a different message."""
    body = _body(guard)
    if not _rejection(entry):
        return False
    test = deepcopy(body[0].test)
    name = (guard.args.posonlyargs + guard.args.args)[0].arg
    for node in ast.walk(test):
        if isinstance(node, ast.Name) and node.id == name:
            node.id = arg
    return ast.dump(test) == ast.dump(entry.test)


def _candidate(text, module, guard):
    helper = guard.name
    tree = ast.parse(text)
    targets = list(_writers(tree))
    if not targets:
        return None
    _functions(tree)
    # Permit a missing call in an already patched module, never a shadow.
    existing = [alias for n in tree.body if isinstance(n, ast.ImportFrom)
                and (n.level, n.module) in ((1, module), (0, "pilots." + module))
                for alias in n.names if alias.name == helper]
    if len(existing) > 1:
        return None
    if existing:
        helper = existing[0].asname or helper
    guarded = set()
    missing = []
    for fn, arg in targets:
        entry = _body(fn)[0]
        if existing and ast.dump(entry) == ast.dump(ast.parse(f"{helper}({arg})").body[0]):
            guarded.add(entry.value.func)
        elif not _inline(guard, entry, arg):
            missing.append((fn, arg))
    if not missing:
        return None
    targets = missing
    for node in ast.walk(tree):
        if node in guarded or (existing and node is existing[0]):
            continue
        if isinstance(node, ast.alias) and (node.name == "*" or
                (node.asname or node.name.split(".")[0]) == helper):
            return None
        if helper in (getattr(node, "name", None), getattr(node, "arg", None),
                       getattr(node, "id", None)):
            return None
    lines = text.splitlines(keepends=True)
    if text.startswith("#!"):
        return None
    edits = {}
    for fn, arg in targets:
        entry = _body(fn)[0]
        if (entry.lineno == fn.lineno or entry.col_offset != 4
                or not lines[entry.lineno - 1].startswith("    ")
                or any(isinstance(n, ast.Name) and n.id == arg and
                       isinstance(n.ctx, (ast.Store, ast.Del)) for n in ast.walk(fn))):
            return None
        edits[entry.lineno - 1] = f"    {helper}({arg})\n"
    position = 1 if ast.get_docstring(tree, clean=False) is not None else 0
    while isinstance(tree.body[position], (ast.Import, ast.ImportFrom)):
        position += 1
    line = tree.body[position - 1].end_lineno if position else 0
    if not existing:
        edits[line] = f"\nfrom .{module} import {helper}\n"
    for index in sorted(edits, reverse=True):
        lines.insert(index, edits[index])
    candidate = "".join(lines)
    # Reject ambiguous line boundaries (multiline strings and inline statements).
    changed = ast.parse(candidate)
    if not existing:
        changed.body.pop(position)
    names = tuple(f.name for f, _ in targets)
    for fn, arg in _writers(changed):
        if fn.name not in names:
            continue
        entry = _body(fn)[0]
        if ast.dump(entry) != ast.dump(ast.parse(f"{helper}({arg})").body[0]):
            raise ValueError("Misplaced check")
        fn.body.remove(entry)
    if ast.dump(changed) != ast.dump(tree):
        raise ValueError("Unexpected change")
    return candidate, names


def propose(revision, source, previous, files, *, cancelled=lambda: False):
    """Scan sibling modules and select regression tests. No target names required."""
    if (type(revision) is not str or not re.fullmatch("[a-f0-9]{40}", revision)
            or type(source) is not str or not re.fullmatch(r"pilots/[a-z][a-z0-9_]*\.py", source)
            or type(previous) is not str or type(files) is not dict or source not in files
            or any(type(p) is not str or type(s) is not str for p, s in files.items())):
        raise ValueError("Invalid local snapshot")
    if cancelled() is not False:
        raise CancelledError()
    snapshot = files.copy()
    guard = _lesson(previous, snapshot[source])
    module = source.split("/")[1][:-3]
    stamp = sha256(json.dumps([source, previous, snapshot], sort_keys=True).encode()).hexdigest()
    graph, _ = index_sources(snapshot)
    reachable = set()
    pending = ["pilots." + module]
    while pending:
        name = pending.pop()
        if name not in reachable:
            reachable.add(name)
            pending.extend(graph[name])
    results = []
    for path, text in sorted(snapshot.items()):
        if cancelled() is not False:
            raise CancelledError()
        if path == source or not re.fullmatch(r"pilots/[a-z][a-z0-9_]*\.py", path):
            continue
        if path[:-3].replace("/", ".") in reachable:
            continue
        match = _candidate(text, module, guard)
        if not match:
            continue
        updated, functions = match
        tests = plan(snapshot, {**snapshot, path: updated})["ready"]
        if not tests or not text.endswith("\n"):
            continue
        patch = "".join(unified_diff(text.splitlines(True), updated.splitlines(True),
                                     "a/" + path, "b/" + path))
        results.append(Proposal(revision, stamp, path, functions, tests, patch))
    if cancelled() is not False:
        raise CancelledError()
    return tuple(results)


def verify(proposal, revision, source, previous, files):
    """Replay on the authoritative snapshot before handing the diff to a reviewer."""
    if type(proposal) is Proposal:
        for expected in propose(revision, source, previous, files):
            if expected == proposal:
                return expected.patch
    raise ValueError("Stale or altered proposal")
