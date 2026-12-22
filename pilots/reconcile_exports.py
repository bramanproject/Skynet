"""Learn a bounded reconciliation function from labelled local CSV examples.

Only projection, exact grouping, integer addition and comparison are available.
No generated code, file access or interpretation of field contents.
"""
import csv
from io import StringIO
from itertools import permutations, product
import re


def _table(text):
    if type(text) is not str or len(text) > 16384 or "\0" in text:
        raise ValueError("Invalid sample")
    try:
        reader = csv.reader(StringIO(text, newline=""), delimiter=";", strict=True)
        headers = tuple(v.strip().casefold() for v in next(reader, []))
        if not 2 <= len(headers) <= 6 or not all(headers) or len(set(headers)) != len(headers):
            raise ValueError("Ambiguous header")
        rows = []
        for row in reader:
            if len(rows) >= 500 or len(row) != len(headers):
                raise ValueError("Invalid row")
            rows.append(dict(zip(headers, row)))
    except csv.Error:
        raise ValueError("Invalid CSV") from None
    if not rows:
        raise ValueError("Empty sample")
    return frozenset(headers), rows


def _group(rows, fields):
    key, amount = fields
    groups = {}
    for number, row in enumerate(rows, 1):
        token, value = row[key], row[amount].strip()
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", token):
            raise ValueError("Invalid identifier")
        if not re.fullmatch(r"[0-9]{1,12}(?:[.,][0-9]{1,2})?", value):
            raise ValueError("Invalid amount")
        units, _, fraction = value.replace(",", ".").partition(".")
        indices, total = groups.get(token, ([], 0))
        indices.append(number)
        groups[token] = (indices, total + 100 * int(units) + int(fraction.ljust(2, "0")))
    return groups


def _diff(left, right):
    keys = list(left) + [k for k in right if k not in left]
    if len({k.casefold() for k in keys}) != len(keys):
        raise ValueError("Ambiguous identifier case")
    report = []
    for key in keys:
        a, x = left.get(key, ([], 0))
        b, y = right.get(key, ([], 0))
        flags = []
        for side, numbers in (("left", a), ("right", b)):
            if not numbers:
                flags.append("missing_" + side)
            elif len(numbers) > 1:
                flags.append("repeat_" + side)
        if a and b and x != y:
            flags.append("total")
        if flags:
            report.append((tuple(a), tuple(b), tuple(flags)))
    return tuple(report)


def learn(examples):
    """Select a unique pair of projections. Retain schemas and field names only."""
    if not 2 <= len(examples) <= 8:
        raise ValueError("Need labelled examples")
    schemas = None
    candidates = set()
    clean = changed = False
    for a, b, expected in examples:
        (ha, ra), (hb, rb) = _table(a), _table(b)
        if schemas is None:
            schemas = ha, hb
            candidates = set(product(permutations(ha, 2), permutations(hb, 2)))
        if schemas != (ha, hb):
            raise ValueError("Training schema changed")
        clean |= expected == ()
        changed |= any("total" in flags for _, _, flags in expected)
        matches = set()
        for first, second in candidates:
            try:
                result = _diff(_group(ra, first), _group(rb, second))
            except ValueError:
                continue
            if result == expected:
                matches.add((first, second))
        candidates = matches
    if not clean or not changed or len(candidates) != 1:
        raise ValueError("Missing or ambiguous evidence")
    (first, second), = candidates

    def compare(left, right):
        (ha, ra), (hb, rb) = _table(left), _table(right)
        if schemas != (ha, hb):
            raise ValueError("Changed schema")
        return _diff(_group(ra, first), _group(rb, second))

    return compare
