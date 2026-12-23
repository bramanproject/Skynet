"""Learn one exact CSV layout for offline purchasing review. No storage or payments."""
import csv
from hashlib import sha256
import io

from pilots.invoice_review import COLUMNS, extract, reconcile


def _read(raw, delimiter, limit):
    if (not isinstance(raw, bytes) or len(raw) > 1024 * 1024 or b"\0" in raw
            or delimiter not in (";", ",", "\t")):
        raise ValueError("Invalid invoice input")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""),
                        delimiter=delimiter, strict=True)
    records = []
    try:
        for i, row in enumerate(reader):
            if i > limit or len(row) != len(COLUMNS) or any(len(v) > 120 for v in row):
                raise ValueError("Invalid invoice record")
            records.append(row)
    except csv.Error:
        raise ValueError("Invalid CSV") from None
    if len(records) < 2:
        raise ValueError("Missing invoice data")
    labels = [v.strip().casefold() for v in records[0]]
    if not all(labels) or len(set(labels)) != len(COLUMNS):
        raise ValueError("Missing or repeated heading")
    # Fingerprints bind to the layout, not to row values or column positions.
    return [sha256(v.encode()).hexdigest() for v in labels], records[1:]


def learn(raw, reference, *, delimiter=";"):
    """Match 2–64 aligned examples to a manually labelled canonical CSV, verbatim."""
    keys, rows = _read(raw, delimiter, 64)
    expected = extract(reference)
    if len(rows) < 2 or len(expected) != len(rows):
        raise ValueError("Need aligned examples")
    vectors = list(zip(*rows))
    fields = []
    for name in COLUMNS:
        target = tuple(row[name] for row in expected)
        if not all(v.strip() for v in target) or vectors.count(target) != 1:
            raise ValueError("Missing or ambiguous correspondence")
        fields.append(keys[vectors.index(target)])
    if len(set(fields)) != len(COLUMNS):
        raise ValueError("Reused column")
    return {"version": 1, "fields": fields}


def review(profile, raw, declared, ranges, *, delimiter=";"):
    """Replay a trusted local profile on new rows, returning only reconciliation flags."""
    keys, rows = _read(raw, delimiter, 500)
    if (type(profile) is not dict or set(profile) != {"version", "fields"}
            or type(profile["version"]) is not int or profile["version"] != 1
            or type(profile["fields"]) is not list or len(profile["fields"]) != len(keys)
            or not all(type(v) is str for v in profile["fields"])
            or set(profile["fields"]) != set(keys)):
        raise ValueError("Invalid profile or changed layout")
    order = [keys.index(key) for key in profile["fields"]]
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, delimiter=";")
    writer.writerow(COLUMNS)
    writer.writerows([row[i] for i in order] for row in rows)
    return reconcile(stream.getvalue().encode(), declared, ranges)
