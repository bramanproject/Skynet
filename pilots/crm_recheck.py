"""Compare anonymized CRM snapshots offline. No records are modified or approved.

python -m pilots.crm_recheck reads a JSON pair of semicolon CSV strings on stdin.
Each header must contain id, email and amount. IDs are exact, opaque and unique.
Only positions and diagnostic codes are returned.
"""
import csv
from decimal import Decimal
from io import StringIO
import json
import re
import sys

from .crm_audit import MAX_BYTES, MAX_ROWS, audit


def _snapshot(text):
    if (type(text) is not str or len(text) > MAX_BYTES or "\0" in text
            or len(text.encode("utf-8")) > MAX_BYTES):
        raise ValueError("Invalid snapshot")
    reader = csv.reader(StringIO(text.removeprefix("\ufeff"), newline=""),
                        delimiter=";", strict=True)
    header = next(reader, [])
    if len(header) != 3 or set(header) != {"id", "email", "amount"}:
        raise ValueError("Expected id, email and amount")
    projected = StringIO(newline="")
    writer = csv.writer(projected, delimiter=";")
    writer.writerow(["email", "amount"])
    entries = {}
    for number, row in enumerate(reader, 1):
        if len(row) != 3 or number > MAX_ROWS:
            raise ValueError("Invalid row")
        fields = dict(zip(header, row))
        key = fields["id"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", key) or key in entries:
            raise ValueError("Missing or ambiguous record key")
        writer.writerow([fields["email"], fields["amount"]])
        entries[key] = (number, fields["email"].strip().casefold(), fields["amount"].strip())

    # Audit the complete table so duplicates across different IDs remain visible.
    checks = audit(projected.getvalue().encode("utf-8")).splitlines()[1:]
    result = {}
    for key, line in zip(entries, checks, strict=True):
        number, email, amount = entries[key]
        position, codes = line.split(";")
        if position != str(number):
            raise ValueError("Audit alignment failed")
        flags = set() if codes == "ok" else set(codes.split("|"))
        if not flags.intersection({"amount_invalid", "amount_missing"}):
            amount = Decimal(amount.replace(",", "."))
        result[key] = (number, email, amount, flags)
    return result


def compare(before, after):
    """Match by ID, never by row position or email. Cleared flags are descriptive."""
    try:
        old, new = _snapshot(before), _snapshot(after)
    except csv.Error:
        raise ValueError("Invalid CSV") from None
    removed = [old[k][0] for k in old if k not in new]
    added = [new[k][0] for k in new if k not in old]
    changes = []
    for key, (first, email, amount, previous) in old.items():
        if key not in new:
            continue
        last, current_email, current_amount, current = new[key]
        fields = []
        if email != current_email:
            fields.append("email")
        if amount != current_amount:
            fields.append("amount")
        if fields or previous or current:
            changes.append(dict(before=first, after=last, fields=fields,
                                cleared=sorted(previous-current), new=sorted(current-previous),
                                remaining=sorted(previous & current)))
    return dict(matched=len(old)-len(removed), removed=removed, added=added, changes=changes,
                needs_review=bool(removed or added or changes))


def from_json(data):
    if type(data) is not bytes or len(data) > 4 * MAX_BYTES:
        raise ValueError("Invalid input")
    pair = json.loads(data.decode("utf-8"))
    if type(pair) is not list or len(pair) != 2:
        raise ValueError("Expected two snapshots")
    return compare(*pair)


if __name__ == "__main__":
    try:
        print(json.dumps(from_json(sys.stdin.buffer.read(4 * MAX_BYTES + 1))))
    except (ValueError, RecursionError):
        raise SystemExit("Expected two valid anonymized CRM snapshots")
