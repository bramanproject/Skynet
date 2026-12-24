"""Audit 32. Check an anonymized CSV against an explicitly approved local mapping."""
import csv
import io

from pilots.column_learning import names
from pilots.crm_audit import MAX_ROWS, audit
from skynet_runtime.skill_cycle import ALIAS


def _approved(headers, email, amount):
    if (type(headers) not in (list, tuple) or not 2 <= len(headers) <= 32
            or any(type(v) is not str for v in (*headers, email, amount))):
        raise ValueError("Invalid mapping")
    schema = names(headers)
    selected = names((email, amount))
    if not set(selected).issubset(schema):
        raise ValueError("Unknown selection")
    # Known aliases can veto a conflict, never supply a missing selection.
    for name in schema:
        field = ALIAS.get(name, name)
        if ((field == "email" and name != selected[0])
                or (field == "amount" and name != selected[1])):
            raise ValueError("Conflicting columns")
    return schema, selected


def audit_mapped(raw, *, headers, email, amount):
    """Supply all approved headers separately from the UTF-8 bytes, in any order.

    Names ignore case and surrounding space. Return only record numbers and flags.
    No mapping is retained. The caller is responsible for obtaining approval.
    """
    schema, selected = _approved(headers, email, amount)
    if type(raw) is not bytes or not 0 < len(raw) <= 16384 or b"\0" in raw:
        raise ValueError("Invalid input")
    try:
        text = raw.decode("utf-8-sig")
        candidates = []
        for delimiter in (",", ";", "\t"):
            reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
            try:
                actual = names(next(reader, []))
            except (ValueError, csv.Error):
                continue
            if reader.line_num == 1 and set(actual) == set(schema):
                candidates.append((reader, actual))
        if len(candidates) != 1:
            raise ValueError("Changed or ambiguous header")
        reader, actual = candidates[0]
        address, total = (actual.index(name) for name in selected)
        projected = io.StringIO(newline="")
        writer = csv.writer(projected, delimiter=";")
        writer.writerow(("email", "amount"))
        for number, row in enumerate(reader, 1):
            if number > MAX_ROWS or len(row) != len(actual):
                raise ValueError("Invalid table dimensions")
            writer.writerow((row[address], row[total]))
        return audit(projected.getvalue().encode(), strict_email=True)
    except (csv.Error, UnicodeError):
        raise ValueError("Malformed CSV") from None
