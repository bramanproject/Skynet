"""Offline CRM pilot. Read a bounded UTF-8 CSV from stdin, emit row numbers and flags only."""
import csv
import io
import re
import sys
from collections import Counter

MAX_BYTES = 1024 * 1024
MAX_ROWS = 500
EMAIL = re.compile(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+")
AMOUNT = re.compile(r"[0-9]{1,12}(?:[.,][0-9]{1,2})?")


def audit(raw):
    if len(raw) > MAX_BYTES or b"\x00" in raw:
        raise ValueError
    data = io.StringIO(raw.decode("utf-8-sig"), newline="")
    rows = csv.reader(data, delimiter=";", strict=True)
    if next(rows, None) != ["email", "amount"]:
        raise ValueError
    checks = []
    counts = Counter()
    for number, row in enumerate(rows, 1):
        if number > MAX_ROWS or len(row) != 2:
            raise ValueError
        email, amount = (cell.strip() for cell in row)
        flags = []
        if len(email) > 254 or not EMAIL.fullmatch(email):
            flags.append("email_format" if email else "email_missing")
            email = ""
        else:
            email = email.casefold()
            counts[email] += 1
        if not amount:
            flags.append("amount_missing")
        elif not AMOUNT.fullmatch(amount) or not any(c in "123456789" for c in amount):
            flags.append("amount_invalid")
        checks.append((number, email, flags))
    if not checks:
        raise ValueError
    report = ["record;checks"]
    for number, email, flags in checks:
        if counts[email] > 1:
            flags.append("email_repeated")
        report.append(f"{number};{'|'.join(flags) or 'ok'}")
    return "\n".join(report) + "\n"


if __name__ == "__main__":
    try:
        result = audit(sys.stdin.buffer.read(MAX_BYTES + 1))
    except (ValueError, csv.Error):
        raise SystemExit("Expected UTF-8 email;amount, 1–500 records, up to 1 MiB.")
    sys.stdout.write(result)
