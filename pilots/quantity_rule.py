"""Learn an integer calculation from labelled, synthetic worksheet rows.

A rule is a sum of signed products of up to three distinct columns each.
Columns may be omitted but never reused. No text is interpreted as code.
"""
from dataclasses import dataclass
from itertools import combinations
from math import prod
from string import ascii_uppercase


def _schema(row):
    if (type(row) is not dict or not 2 <= len(row) <= 5
            or any(type(k) is not str or len(k) != 1 or k not in ascii_uppercase
                   for k in row)
            or any(type(v) is not int or abs(v) > 10**6 for v in row.values())):
        raise ValueError("Expected bounded integer columns")
    return tuple(sorted(row))


def _expressions(columns):
    # The first unused column is skipped or starts exactly one product.
    # This removes permutations of both factors and terms.
    if not columns:
        yield ()
        return
    first, *rest = columns
    yield from _expressions(rest)
    for size in range(min(2, len(rest)) + 1):
        for factors in combinations(rest, size):
            remaining = [c for c in rest if c not in factors]
            for tail in _expressions(remaining):
                for sign in (1, -1):
                    yield ((sign, (first,) + factors),) + tail


@dataclass(frozen=True)
class Rule:
    columns: tuple
    terms: tuple

    def _value(self, row):
        return sum(sign * prod(row[k] for k in fields) for sign, fields in self.terms)

    def __call__(self, row):
        if _schema(row) != self.columns:
            raise ValueError("Changed schema")
        return self._value(row)


@dataclass(frozen=True)
class Outcome:
    status: str
    rule: Rule | None = None


def _samples(batch, minimum, columns=None):
    if type(batch) not in (tuple, list) or not minimum <= len(batch) <= 64:
        raise ValueError("Invalid sample count")
    result = []
    for case in batch:
        if type(case) not in (tuple, list) or len(case) != 2:
            raise ValueError("Expected labelled rows")
        row, expected = case
        keys = _schema(row)
        if columns is None:
            columns = keys
        if columns != keys or type(expected) is not int or abs(expected) > 5 * 10**18:
            raise ValueError("Invalid sample")
        result.append((row.copy(), expected))
    return columns, result


def discover(training, control, *, previous=None):
    """Reuse a working rule or require a unique fit before checking unseen rows.

    Pass only a previous Rule from this module. A failure returns no callable
    and never modifies the caller's prior result.
    """
    columns, train = _samples(training, 3)
    _, check = _samples(control, 2, columns)
    rows = train + check

    def distinct(keys):
        return len({tuple(row[k] for k in keys) for row, _ in rows}) == len(rows)

    if not distinct(columns):
        raise ValueError("Repeated input")
    if previous is not None and type(previous) is not Rule:
        raise ValueError("Invalid previous rule")

    def fits(rule, samples):
        return all(rule._value(row) == target for row, target in samples)

    if previous is not None and previous.columns == columns and fits(previous, train):
        chosen, status = previous, "reuse"
    else:
        chosen, status = None, "learned"
        for terms in _expressions(columns):
            if not terms:
                continue
            candidate = Rule(columns, terms)
            if fits(candidate, train):
                if chosen is not None:
                    return Outcome("ambiguous")
                chosen = candidate
        if chosen is None:
            return Outcome("unsupported")

    used = tuple(k for _, fields in chosen.terms for k in fields)
    if not distinct(used):
        raise ValueError("Repeated input on selected columns")
    if not fits(chosen, check):
        return Outcome("failed_check")
    return Outcome(status, chosen)
