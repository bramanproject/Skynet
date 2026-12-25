"""Apply restricted repairs to immutable local Git objects only.

No checkout, filters, refs, project imports, target execution or automatic release.
An unchanged input tree is always the rollback point. Review is a separate gate.
"""
import ast
from concurrent.futures import CancelledError
from dataclasses import dataclass
import re
import operator
from pathlib import Path
import sys

from .integer_repair import _build, propose
from .repair_scan import _git, _index, _load
from .review_dispatch import dispatch


@dataclass(frozen=True)
class Staged:
    base: str
    tree: str
    count: int
    pairs: tuple


def _reject(node, value):
    """Interpret only a validated predicate on built-in examples. No eval or target imports."""
    if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
        return any(_reject(term, value) for term in node.values)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return not _reject(node.operand, value)
    if isinstance(node, ast.Call):
        return isinstance(value, {"bool": bool, "int": int}[node.args[1].id])
    if isinstance(node, ast.Compare):
        ops = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge}
        values = [term.value if isinstance(term, ast.Constant) else value
                  for term in [node.left, *node.comparators]]
        return all(ops[type(op)](values[i], values[i+1]) for i, op in enumerate(node.ops))
    raise ValueError("Unsupported predicate")


def _exercise(original, candidate):
    numbers = [n.value for n in ast.walk(original) if isinstance(n, ast.Constant)]
    cap = max(numbers) if len(numbers) == 2 else None
    cases = [True, False, None, "1", 1.0, -1, 0, 1, 2]
    if cap is not None:
        cases += [cap, cap + 1]
    for value in cases:
        valid = type(value) is int and value > 0 and (cap is None or value <= cap)
        if _reject(candidate, value) == valid or _reject(original, value) != (
                not valid and value is not True):
            raise ValueError("Contract or counterexample failed")


def _inspect(before, after, count):
    """Reverse only a leading bool veto and require AST identity elsewhere."""
    old, new = ast.parse(before), ast.parse(after)
    pairs = []
    for a, b in zip([n for n in ast.walk(old) if isinstance(n, ast.If)],
                    [n for n in ast.walk(new) if isinstance(n, ast.If)], strict=True):
        if ast.dump(a.test) == ast.dump(b.test):
            continue
        if not (isinstance(b.test, ast.BoolOp) and isinstance(b.test.op, ast.Or)
                and len(b.test.values) == 3):
            raise ValueError("Unexpected condition")
        guard = ast.unparse(b.test.values[0])
        m = re.fullmatch(r"isinstance\(([a-z_]\w*), bool\)", guard)
        if not m or ast.unparse(b.test.values[1]) != f"not isinstance({m[1]}, int)":
            raise ValueError("Wrong veto")
        # Only normalized expressions reach the reviewer, never surrounding code.
        name = m[1]
        bound = ast.unparse(b.test.values[2])
        if bound not in (f"{name} <= 0", f"{name} < 1", f"0 >= {name}", f"not {name} > 0") and not (
                re.fullmatch(r"not 1 <= " + name + r" <= [1-9][0-9]*", bound)):
            raise ValueError("Unexpected bound")
        _exercise(a.test, b.test)
        pairs.append(tuple(re.sub(r"\b" + name + r"\b", "value", ast.unparse(t))
                           for t in (a.test, b.test)))
        b.test.values.pop(0)
    if len(pairs) != count or ast.dump(old) != ast.dump(new):
        raise ValueError("Unexpected edit outside guard")
    return pairs


def _replace(root, tree, changes):
    rows = _git(root, "ls-tree", "-z", tree).split(b"\0")[:-1]
    remaining = changes.copy()
    for i, row in enumerate(rows):
        meta, raw = row.split(b"\t", 1)
        name = raw.decode()
        if name in remaining:
            mode, kind, oid = meta.split()
            value = remaining.pop(name)
            if isinstance(value, dict) and kind == b"tree":
                value = _replace(root, oid.decode(), value)
            elif kind != b"blob" or mode not in (b"100644", b"100755"):
                raise ValueError("Not a regular target")
            rows[i] = b" ".join((mode, kind, value.encode())) + b"\t" + raw
    if remaining:
        raise ValueError("Incomplete snapshot")
    return _git(root, "mktree", "-z", data=b"\0".join(rows) + b"\0").decode().strip()


def stage(root, base, *, cancelled=lambda: False):
    if not re.fullmatch("[0-9a-f]{40}", base) or _git(root, "cat-file", "-t", base) != b"tree\n":
        raise ValueError("Expected an exact Git tree")
    def check():
        if cancelled() is not False:
            raise CancelledError()
    check()
    index = {p: oid for p, oid in _index(root, base).items()
             if re.fullmatch(r"(pilots|skynet_runtime)/[a-z][a-z0-9_]*\.py", p)}
    if not index:
        raise ValueError("Missing packages")
    changes, pairs = {}, []
    for path, source in _load(root, index).items():
        check()
        report, fixed = _build(path, source, cancelled=cancelled)
        if not report.findings:
            continue
        pairs.extend(_inspect(source, fixed, len(report.findings)))
        if propose(path, fixed).findings:
            raise ValueError("Repair is not stable")
        package, file = path.split("/")
        blob = _git(root, "hash-object", "-w", "--stdin", data=fixed.encode()).decode().strip()
        changes.setdefault(package, {})[file] = blob
    check()
    tree = _replace(root, base, changes) if changes else base
    check()
    return Staged(base, tree, len(pairs), tuple(sorted(set(pairs))))


def on_failure(root):
    """Attach an isolated candidate to a failing check. Never green the original."""
    root = Path(root)
    if not (root / ".git").is_dir():
        return "No local Git database"
    def head():
        return _git(root, "rev-parse", "--verify", "HEAD^{tree}").decode().strip()
    base = head()
    index = _index(root, base)
    sources = _load(root, {p: oid for p, oid in index.items() if re.fullmatch(r"(pilots|skynet_runtime)/[a-z][a-z0-9_]*\.py", p)})
    def unchanged():
        local = {path.relative_to(root).as_posix() for folder in ("pilots", "skynet_runtime")
                 for path in (root / folder).glob("[a-z]*.py")}
        return head() == base and local == sources.keys() and all(
            not (root / path).parent.is_symlink() and not (root / path).is_symlink() and (root / path).read_bytes() == source.encode()
            for path, source in sources.items())
    if not unchanged():
        return "Working copy changed"
    result = stage(root, base)
    if not unchanged() or not result.count:
        return "No matching revision"
    return f"Verified {result.count} guard(s) in isolated tree {result.tree} from {base}"


def review(root, db, sha, current_sha, plan, identities, *, send, lookup=None,
           recover=None, cancelled=False):
    """Pin the source commit and blind all guards as one pair for a trusted adapter."""
    if not re.fullmatch("[0-9a-f]{40}", sha) or current_sha() != sha:
        raise ValueError("Stale revision")
    if _git(root, "cat-file", "-t", sha) != b"commit\n":
        raise ValueError("Expected commit")
    result = stage(root, _git(root, "rev-parse", sha + "^{tree}").decode().strip())
    if not result.count:
        raise ValueError("No changes to review")
    items = {key: "\n".join(pair[i] for pair in result.pairs)
             for i, key in enumerate(("original", "candidate"))}
    criterion = ("Each Python expression rejects invalid inputs when true. Accept only "
                 "positive integers within any given cap. Reject booleans. Give a counterexample.")
    response = dispatch(db, sha, criterion, items, plan, identities, send=send,
                        current_sha=current_sha, lookup=lookup, recover=recover, cancelled=cancelled)
    if current_sha() != sha:
        raise ValueError("Stale result")
    agreed = response["status"] == "reviewed" and response["decisions"] == {
        "original": False, "candidate": True}
    return result, response, agreed


if __name__ == "__main__":
    item = stage(".", sys.argv[1])
    print(item.base, item.tree, item.count)
