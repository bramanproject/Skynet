"""Audit 44. Infer a delivery naming function for synthetic manifests in memory."""
from dataclasses import dataclass

from .file_pairs import _parse


def _read(names, separator, schema=None, limit=500):
    if type(separator) is not str or separator not in ("_", "-"):
        raise ValueError("Invalid separator")
    shape, rows = _parse(names, separator, schema, limit)
    if len({s.lower() for s in names}) != len(rows):
        raise ValueError("Repeated basename")
    return shape, rows


@dataclass(frozen=True)
class Naming:
    """An integer copies a component. A string denotes a fixed label."""
    source: tuple
    target: tuple
    parts: tuple

    def __call__(self, names):
        separator, shape = self.source
        _, rows = _read(names, separator, shape)
        if not rows:
            raise ValueError("No inputs")
        joiner, output = self.target
        expected = tuple(joiner.join(row[p] if type(p) is int else p for p in self.parts)
                         + "." + output[1] for row in rows)
        # Reject collisions (including differences only in case) and long results.
        _read(expected, joiner, output)
        return expected

    def check(self, names, received):
        """One-based missing and unexpected positions. Order is immaterial."""
        expected = self(names)
        _read(received, *self.target)
        def absent(sequence, other):
            known = set(other)
            return tuple(i for i, value in enumerate(sequence, 1) if value not in known)
        return absent(expected, received), absent(received, expected)


def infer(training, control, *, source_sep="_", target_sep="_"):
    """Use aligned (input, output) pairs. Never resolve a tie with the exam.

    Grammar: reorder, repeat or omit input components and insert constants.
    Target extensions must be lowercase. This does not inspect files.
    """
    def split(batch, minimum):
        if (type(batch) not in (tuple, list) or not minimum <= len(batch) <= 32
                or any(type(pair) not in (tuple, list) or len(pair) != 2 for pair in batch)):
            raise ValueError("Invalid examples")
        left, right = zip(*batch)
        source, x = _read(left, source_sep)
        target, y = _read(right, target_sep)
        if any(not name.endswith("." + target[1]) for name in right):
            raise ValueError("Expected lowercase target extension")
        return source, x, target, y, left, right

    source, x, target, y, _, _ = split(training, 3)
    columns = list(zip(*x))
    parts = []
    for values in zip(*y):
        choices = [i for i, column in enumerate(columns) if column == values]
        if len(set(values)) == 1:
            choices.append(values[0])
        if len(choices) != 1:
            raise ValueError("Unknown or ambiguous component")
        parts.append(choices[0])
    rule = Naming((source_sep, source), (target_sep, target), tuple(parts))
    _, _, _, check_rows, unseen, expected = split(control, 2)
    # Changing a discarded token, case or extension cannot create fresh evidence.
    seen = {tuple(part.lower() for part in row) for row in y}
    predicted = rule(unseen)
    if predicted != expected or any(tuple(s.lower() for s in row) in seen for row in check_rows):
        raise ValueError("Control mismatch or reused example")
    return rule
