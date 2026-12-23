"""Learn an integer calculation from labelled, synthetic worksheet rows.

A rule is a sum of signed products of up to three distinct columns each.
Columns may be omitted but never reused. No text is interpreted as code.
"""
from dataclasses import dataclass
from itertools import combinations
from math import prod
from string import ascii_uppercase
import re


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


def _check(rule, rows, control, status):
    used = tuple(k for _, fields in rule.terms for k in fields)
    if len({tuple(row[k] for k in used) for row, _ in rows}) != len(rows):
        raise ValueError("Repeated input on selected columns")
    if not all(rule(row) == target for row, target in control):
        return Outcome("failed_check")
    return Outcome(status, rule)


def discover(training, control, *, previous=None):
    """Reuse a working rule or require a unique fit before checking unseen rows.

    Pass only a previous Rule from this module. A failure returns no callable
    and never modifies the caller's prior result.
    """
    columns, train = _samples(training, 3)
    _, check = _samples(control, 2, columns)
    rows = train + check

    if len({tuple(row[k] for k in columns) for row, _ in rows}) != len(rows):
        raise ValueError("Repeated input")
    if previous is not None:
        _validate(previous)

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

    return _check(chosen, rows, check, status)


def _validate(rule):
    """Apply the search grammar to reused rules, including hand-built objects."""
    if (type(rule) is not Rule or type(rule.columns) is not tuple
            or not 2 <= len(rule.columns) <= 5
            or any(type(c) is not str or len(c) != 1 or c not in ascii_uppercase
                   for c in rule.columns)
            or tuple(sorted(set(rule.columns))) != rule.columns
            or type(rule.terms) is not tuple or not 1 <= len(rule.terms) <= len(rule.columns)):
        raise ValueError("Invalid rule")
    unused = set(rule.columns)
    prior = ""
    for term in rule.terms:
        if type(term) is not tuple or len(term) != 2:
            raise ValueError("Invalid operation")
        sign, fields = term
        if (type(sign) is not int or sign not in (-1, 1)
                or type(fields) is not tuple or not 1 <= len(fields) <= 3
                or any(type(k) is not str or k not in unused for k in fields)
                or tuple(sorted(set(fields))) != fields or fields[0] <= prior):
            raise ValueError("Invalid factors")
        prior = fields[0]
        unused.difference_update(fields)


def encode(outcome):
    """Return a versioned data string only. The caller handles storage."""
    if type(outcome) is not Outcome or outcome.status not in ("learned", "reuse"):
        raise ValueError("No successful outcome")
    rule = outcome.rule
    _validate(rule)
    steps = "".join(("+" if sign == 1 else "-") + "".join(fields)
                    for sign, fields in rule.terms)
    return "Q1:" + "".join(rule.columns) + ":" + steps


def replay(record, control):
    """Recheck a saved operation sequence without learning from the exam.

    The caller supplies independent labelled rows. No record can attest to
    its own history. Return no rule on disagreement, never retrain here.
    """
    if (type(record) is not str or len(record) > 19
            or not re.fullmatch(r"Q1:[A-Z]{2,5}:(?:[+-][A-Z]{1,3}){1,5}", record)):
        raise ValueError("Invalid record")
    _, columns, steps = record.split(":")
    rule = Rule(tuple(columns), tuple((1 if sign == "+" else -1, tuple(fields))
                                      for sign, fields in re.findall(r"([+-])([A-Z]+)", steps)))
    _validate(rule)
    _, check = _samples(control, 2, rule.columns)
    return _check(rule, check, check, "reuse")
