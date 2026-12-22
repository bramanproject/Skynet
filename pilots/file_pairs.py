"""Infer a document pairing rule from labelled synthetic manifests.

No file access. Each result group contains positions on the two sides.
Only a one-to-one group is a match. Missing or repeated keys need review.
"""
from dataclasses import dataclass
from itertools import combinations, permutations
import re


def _parse(names, separator, schema=None, limit=500):
    if type(names) not in (tuple, list) or len(names) > limit:
        raise ValueError("Invalid manifest")
    rows = []
    for name in names:
        if type(name) is not str or len(name) > 160:
            raise ValueError("Invalid name")
        stem, _, ext = name.rpartition(".")
        parts = stem.split(separator)
        if (not re.fullmatch(r"[a-zA-Z0-9]{1,10}", ext) or not 1 <= len(parts) <= 5
                or not all(re.fullmatch(r"[a-zA-Z0-9]{1,48}", p) for p in parts)):
            raise ValueError("Expected simple basenames")
        shape = len(parts), ext.lower()
        if schema is not None and schema != shape:
            raise ValueError("Manifest schema changed")
        schema = shape
        rows.append(parts)
    return schema, rows


def _groups(left, right, fields):
    groups = {}
    spelling = {}
    for side, rows in enumerate((left, right)):
        for pos, parts in enumerate(rows, 1):
            key = tuple(parts[i] for i in fields[side])
            folded = tuple(s.lower() for s in key)
            if spelling.setdefault(folded, key) != key:
                raise ValueError("Ambiguous identifier case")
            groups.setdefault(key, ([], []))[side].append(pos)
    return tuple((tuple(a), tuple(b)) for a, b in groups.values())


@dataclass(frozen=True)
class Pairing:
    separator: str
    schemas: tuple
    fields: tuple

    def __call__(self, left, right):
        _, a = _parse(left, self.separator, self.schemas[0])
        _, b = _parse(right, self.separator, self.schemas[1])
        if not (a or b):
            raise ValueError("No files to compare")
        return _groups(a, b, self.fields)


def learn(examples, *, separator="_"):
    """Match all labels exactly. Keep only the schema and one unique projection.

    Supply 2–8 (left, right, groups) triples of up to 32 names per side.
    Groups use tuples of one-based positions in first-seen key order, left
    then right. Include both a complete delivery and a discrepancy.
    """
    if (separator not in ("_", "-") or type(examples) not in (list, tuple)
            or not 2 <= len(examples) <= 8):
        raise ValueError("Invalid training set")
    schemas = (None, None)
    candidates = None
    clean = broken = False
    for example in examples:
        if type(example) not in (list, tuple) or len(example) != 3:
            raise ValueError("Expected a labelled pair")
        left, right, labels = example
        a, rows = _parse(left, separator, schemas[0], 32)
        b, other = _parse(right, separator, schemas[1], 32)
        if not rows or not other or type(labels) is not tuple:
            raise ValueError("Expected nonempty training manifests and tuple labels")
        if not 1 <= len(labels) <= len(rows) + len(other):
            raise ValueError("Invalid group count")
        for group in labels:
            if type(group) is not tuple or len(group) != 2:
                raise ValueError("Expected paired position lists")
            for positions in group:
                if (type(positions) is not tuple or len(positions) > 32
                        or any(type(pos) is not int for pos in positions)):
                    raise ValueError("Expected integer positions")
        schemas = (a, b)
        if candidates is None:
            # Left indices are ordered to avoid counting the same key twice.
            candidates = [(i, j) for width in (1, 2)
                          for i in combinations(range(a[0]), width)
                          for j in permutations(range(b[0]), width)]
        matches = []
        for fields in candidates:
            try:
                result = _groups(rows, other, fields)
            except ValueError:
                continue
            if result == labels:
                matches.append(fields)
        if not matches:
            raise ValueError("No matching rule")
        candidates = matches
        complete = all(len(x) == len(y) == 1 for x, y in labels)
        clean |= complete
        broken |= not complete
    if not clean or not broken or len(candidates) != 1:
        raise ValueError("Missing or ambiguous evidence")
    return Pairing(separator, schemas, candidates[0])
