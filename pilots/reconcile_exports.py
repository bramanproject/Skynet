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


def _items(rows, fields):
    key, amount, *quantity = fields
    for row in rows:
        token, value = row[key], row[amount].strip()
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", token):
            raise ValueError("Invalid identifier")
        if not re.fullmatch(r"[0-9]{1,12}(?:[.,][0-9]{1,2})?", value):
            raise ValueError("Invalid amount")
        units, _, fraction = value.replace(",", ".").partition(".")
        factor = 1
        if quantity:
            count = row[quantity[0]].strip()
            if not re.fullmatch(r"[1-9][0-9]{0,5}", count):
                raise ValueError("Invalid quantity")
            factor = int(count)
        yield token, 100 * int(units) + int(fraction.ljust(2, "0")), factor


def _group(rows, fields):
    groups = {}
    for number, (token, cents, factor) in enumerate(_items(rows, fields), 1):
        indices, total = groups.get(token, ([], 0))
        indices.append(number)
        groups[token] = (indices, total + factor * cents)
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


def _infer(examples):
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

    return schemas, first, second


def _build(schemas, first, second):
    def compare(left, right):
        (ha, ra), (hb, rb) = _table(left), _table(right)
        if schemas != (ha, hb):
            raise ValueError("Changed schema")
        return _diff(_group(ra, first), _group(rb, second))

    return compare


def learn(examples):
    return _build(*_infer(examples))


def _evidence(case, fields):
    """Compare the actual operands, preserving identifiers and repeated rows."""
    return tuple(sorted(_items(_table(text)[1], projection))
                 for text, projection in zip(case[:2], fields))


def repair(examples, failure, holdout):
    """Diagnose an isolated total mismatch. Try one additional quantity field.

    Neither the original plan nor the samples are modified. A holdout may veto
    a unique repair, never select one from several otherwise valid candidates.
    """
    schemas, first, second = _infer(examples)
    original = _build(schemas, first, second)
    left, right, expected = failure
    actual = original(left, right)
    if expected != () or not actual or any(flags != ("total",) for _, _, flags in actual):
        raise ValueError("Not an isolated totals failure")
    if any(holdout[:2] == case[:2] for case in (*examples, failure)):
        raise ValueError("Need a separate holdout")
    repairs = []
    for side, fields in enumerate((first, second)):
        for field in schemas[side].difference(fields):
            pair = [first, second]
            pair[side] = fields + (field,)
            candidate = _build(schemas, *pair)
            try:
                if all(candidate(a,b) == label for a,b,label in (failure, *examples)):
                    repairs.append((candidate, pair))
            except ValueError:
                continue
    if len(repairs) != 1:
        raise ValueError("Missing or ambiguous repair")
    (candidate, fields), = repairs
    observed = candidate(*holdout[:2])
    sample = _evidence(holdout, fields)
    if any(_evidence(case, fields) == sample for case in (*examples, failure)):
        raise ValueError("Need a separate holdout")
    if observed != holdout[2]:
        raise ValueError("Regression on independent sample")
    return candidate
