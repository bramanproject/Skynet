"""Suggest guards for positive integer contracts. Never import or run the target."""
import ast
from concurrent.futures import CancelledError
from dataclasses import dataclass
from difflib import unified_diff
from hashlib import sha256
from pathlib import Path
import re


@dataclass(frozen=True)
class Review:
    path: str
    digest: str
    findings: tuple
    diff: str


def _field(stmt):
    if len(stmt.body) != 1 or not isinstance(stmt.body[0], ast.Raise):
        return
    error = stmt.body[0].exc
    if not (isinstance(error, ast.Call) and isinstance(error.func, ast.Name)
            and error.func.id == "ValueError" and len(error.args) == 1
            and isinstance(error.args[0], ast.Constant)):
        return
    test = stmt.test
    if not (isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or)
            and len(test.values) == 2):
        return
    first, bound = map(ast.unparse, test.values)
    match = re.fullmatch(r"not isinstance\(([a-z_]\w*), int\)", first)
    if not match:
        return
    name = match[1]
    if not re.fullmatch(name + r" must be (a positive integer|an integer from 1 to [1-9][0-9]*)\.",
                        str(error.args[0].value)):
        return
    if bound in (name + " <= 0", name + " < 1", "0 >= " + name, "not " + name + " > 0") or re.fullmatch(
            r"not 1 <= " + name + r" <= [1-9][0-9]*", bound):
        return name


def _build(path, source, *, cancelled=lambda: False):
    if not re.fullmatch(r"(pilots|skynet_runtime)/[a-z][a-z0-9_]*\.py", path):
        raise ValueError("Unexpected module")
    tree = ast.parse(source)
    lines = source.encode().splitlines(keepends=True)
    edits = []
    reserved = {"int", "bool", "isinstance", "ValueError"}
    for node in ast.walk(tree):
        if cancelled() is not False:
            raise CancelledError()
        if ((isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store) and node.id in reserved)
                or isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name in reserved
                or isinstance(node, ast.MatchMapping) and node.rest in reserved
                or isinstance(node, ast.arg) and node.arg in reserved
                or isinstance(node, ast.alias) and (node.asname or node.name) in reserved | {"*"}
                or isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                and node.name in reserved):
            raise ValueError("Ambiguous builtins")
        if isinstance(node, ast.If):
            name = _field(node)
            if name:
                guard = node.test.values[0]
                edits.append((guard.lineno, guard.col_offset, name))
    for line, offset, name in sorted(edits, reverse=True):
        row = lines[line-1]
        lines[line-1] = row[:offset] + f"isinstance({name}, bool) or ".encode() + row[offset:]
    candidate = b"".join(lines).decode()
    ast.parse(candidate)
    diff = "".join(unified_diff(source.splitlines(True), candidate.splitlines(True),
                                "a/" + path, "b/" + path))
    return Review(path, sha256(source.encode()).hexdigest(), tuple(sorted(edits)), diff), candidate


def propose(path, source, *, cancelled=lambda: False):
    return _build(path, source, cancelled=cancelled)[0]


def verify(review, source):
    if type(review) is not Review or review != propose(review.path, source):
        raise ValueError("Stale or altered review")
    return review.diff


def scan(root, *, cancelled=lambda: False):
    """Check the two Python packages in the local snapshot, no file writes."""
    for module in ("pilots", "skynet_runtime"):
        directory = Path(root) / module
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("Use a complete local snapshot")
        for path in sorted(directory.glob("[a-z]*.py")):
            if path.is_symlink() or not path.is_file():
                raise ValueError("Expected a regular file")
            report = propose(module + "/" + path.name, path.read_bytes().decode(),
                             cancelled=cancelled)
            if report.findings:
                verify(report, path.read_bytes().decode())
                yield report


if __name__ == "__main__":
    for report in scan(Path.cwd()):
        print(report.diff, end="")
