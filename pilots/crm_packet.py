"""Audits 32 and 40. Prepare a local review packet from an anonymized CSV.

python -m pilots.crm_packet --email Recipient --amount Total < sample.csv > review.zip
"""
import argparse
import csv
from io import BytesIO, StringIO
import sys
from unicodedata import normalize
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from .crm_audit import MAX_BYTES, MAX_ROWS, audit
from .crm_document import document
from .crm_slides import slides
from .csv_workbook import workbook


def _key(name):
    if type(name) is not str or not name.strip():
        raise ValueError("Expected a nonempty column name")
    return normalize("NFC", name.strip().casefold())


def _project(raw, email, amount, delimiter):
    if type(raw) is not bytes or len(raw) > MAX_BYTES or b"\0" in raw:
        raise ValueError("Invalid input")
    if delimiter not in (";", ",", "\t"):
        raise ValueError("Unsupported delimiter")
    rows = csv.reader(StringIO(raw.decode("utf-8-sig"), newline=""),
                      delimiter=delimiter, strict=True)
    header = next(rows, [])
    if not 2 <= len(header) <= 32:
        raise ValueError("Expected 2 to 32 columns")
    names = [_key(name) for name in header]
    address, total = _key(email), _key(amount)
    if (len(set(names)) != len(names) or address == total
            or address not in names or total not in names):
        raise ValueError("Unknown or ambiguous mapping")
    i, j = names.index(address), names.index(total)

    selected = StringIO(newline="")
    writer = csv.writer(selected, delimiter=";")
    writer.writerow(["email", "amount"])
    for number, row in enumerate(rows, 1):
        if number > MAX_ROWS or len(row) != len(names):
            raise ValueError("Invalid table dimensions")
        writer.writerow([row[i], row[j]])
    return selected.getvalue().encode("utf-8")


def packet(raw, *, email, amount, delimiter=";"):
    """Return ZIP bytes containing only row checks, a checklist and a summary."""
    try:
        selected = _project(raw, email, amount, delimiter)
        report = audit(selected)
    except (UnicodeError, csv.Error):
        raise ValueError("Malformed UTF-8 CSV") from None

    result = BytesIO()
    with ZipFile(result, "w") as archive:
        for name, content in (
            ("checks.xlsx", workbook(report, ["record", "checks"])),
            ("review.docx", document(report)),
            ("summary.html", slides(selected).encode("utf-8")),
        ):
            archive.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
    return result.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Review an anonymized UTF-8 CSV offline")
    parser.add_argument("--email", required=True, help="Email column header")
    parser.add_argument("--amount", required=True, help="Amount column header")
    separators = {"semicolon": ";", "comma": ",", "tab": "\t"}
    parser.add_argument("--separator", choices=separators, default="semicolon")
    args = parser.parse_args()
    try:
        data = packet(sys.stdin.buffer.read(MAX_BYTES + 1), email=args.email,
                      amount=args.amount, delimiter=separators[args.separator])
    except ValueError:
        raise SystemExit("Check CSV, mapping and limits (1 MiB, 1-500 records, 2-32 columns)") from None
    sys.stdout.buffer.write(data)
