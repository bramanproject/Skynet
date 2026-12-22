"""Audit 48. Offline diagnostics for one grouping assignment, never an approval."""
import ast
from decimal import Decimal
from textwrap import dedent


def trials():
    """Synthetic (prior cents, unit price, quantity) in observation order."""
    return ((0, "2.35", 1), (0, "2.35", 3), (100, "2.35", 3), (0, "0.02", 7))


def _second_reader(observations):
    """Simulated blind reviewer. Only the four integer results are visible."""
    cases = trials()
    if (type(observations) not in (tuple, list) or len(observations) != len(cases)
            or any(type(value) is not int for value in observations)):
        return None
    mismatches = []
    for index, (prior, price, count) in enumerate(cases, 1):
        # Independent decimal ledger, using repeated additions instead of the parser.
        balance = Decimal(prior) / 100
        for _ in range(count):
            balance += Decimal(price)
        if observations[index - 1] != int(balance * 100):
            mismatches.append(index)
    return tuple(mismatches)


def _shape(line):
    """Recognize the narrow assignment used in the export pilot. Never execute it."""
    if type(line) is not str or len(line) > 2048:
        return "unsupported"
    try:
        body = ast.parse(dedent(line)).body
        if len(body) != 1 or not isinstance(body[0], ast.Assign):
            return "unsupported"
        assignment = body[0]
        if len(assignment.targets) != 1 or not isinstance(assignment.value, ast.Tuple):
            return "unsupported"
        fields = assignment.value.elts
        target = ast.parse("groups[token] = 0").body[0].targets[0]
        if (ast.dump(target) != ast.dump(assignment.targets[0]) or len(fields) != 2
                or not isinstance(fields[0], ast.Name) or fields[0].id != "indices"):
            return "unsupported"
        expected = ast.parse(
            'total + factor * (100 * int(units) + int(fraction.ljust(2, "0")))',
            mode="eval").body
        allowed_calls = {ast.dump(node) for node in ast.walk(expected)
                         if isinstance(node, ast.Call)}
        for node in ast.walk(fields[1]):
            if isinstance(node, ast.Call) and ast.dump(node) not in allowed_calls:
                return "unsupported"
        if ast.dump(fields[1]) != ast.dump(expected):
            return "changed_formula"
        return "matches_shape"
    except (SyntaxError, ValueError, RecursionError, UnicodeError):
        return "unsupported"


def review(line, observations):
    """Return structural finding and one-based failed cases (None if unverified).

    Observations are supplied separately. Agreement cannot establish their origin
    or validate surrounding code, and conveys no authority to run or deploy it.
    """
    return _shape(line), _second_reader(observations)
