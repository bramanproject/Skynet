"""Offline product hypotheses based on anonymous crm_audit reports only.

Input is a JSON list of [local order number, revision number, report text].
Order numbers must be stable across revisions. Different orders can belong to
the same customer. This measures recurrence, not willingness to pay.
"""
from collections import Counter
import json
import sys

from .crm_audit import MAX_ROWS


IDEAS = {
    "email_missing": "Подсветить пропуски адресов до импорта",
    "email_format": "Проверять формат адресов при вводе",
    "email_repeated": "Предложить сверку повторных адресов без слияния заказов",
    "amount_missing": "Отмечать пустые суммы отдельно от нулевых",
    "amount_invalid": "Проверять формат и знак суммы до импорта",
}
MAX_REPORTS = 100
MAX_TEXT = 64 * (MAX_ROWS + 1)


def _counts(report):
    if type(report) is not str or len(report) > MAX_TEXT:
        raise ValueError("Invalid report")
    lines = report.splitlines()
    if not 2 <= len(lines) <= MAX_ROWS + 1 or lines[0] != "record;checks":
        raise ValueError("Expected audit output")
    counts = Counter()
    for pos, line in enumerate(lines[1:], 1):
        number, _, value = line.partition(";")
        if number != str(pos):
            raise ValueError("Invalid row sequence")
        if value == "ok":
            continue
        flags = value.split("|")
        if (not set(flags) <= IDEAS.keys()
                or len({flag.partition("_")[0] for flag in flags}) != len(flags)):
            raise ValueError("Unexpected checks")
        counts.update(flags)
    if counts["email_repeated"] == 1:
        raise ValueError("Incomplete duplicate group")
    return counts, len(lines) - 1


def shortlist(history):
    """Count each problem once per order, using only its latest revision."""
    if type(history) is not list or len(history) > MAX_REPORTS:
        raise ValueError("Invalid history")
    seen = {}
    latest = {}
    largest = {}
    for entry in history:
        if type(entry) is not list or len(entry) != 3:
            raise ValueError("Invalid entry")
        order, revision, report = entry
        if not all(type(v) is int and 0 < v < 10**18 for v in (order, revision)):
            raise ValueError("Expected positive local numbers")
        counts, size = _counts(report)
        largest[order] = max(size, largest.get(order, 0))
        if seen.setdefault((order, revision), report) != report:
            raise ValueError("Conflicting reports for one revision")
        if order not in latest or revision > latest[order][0]:
            latest[order] = revision, counts, size

    orders, rows = Counter(), Counter()
    shorter = 0
    for order, (_, counts, size) in latest.items():
        if size < largest[order]:
            shorter += 1
        orders.update(counts.keys())
        rows.update(counts)
    ideas = [
        dict(code=code, idea=IDEAS[code], orders=orders[code], rows=rows[code])
        for code in sorted(orders, key=lambda k: (-orders[k], k))
        if orders[code] >= 2
    ]
    result = dict(orders=len(latest), ideas=ideas)
    # A shorter report may be intentional. Equal lengths do not prove identity.
    if shorter:
        result["shorter_orders"] = shorter
    return result


if __name__ == "__main__":
    limit = 2 * MAX_REPORTS * MAX_TEXT
    try:
        raw = sys.stdin.buffer.read(limit + 1)
        if len(raw) > limit:
            raise ValueError
        result = shortlist(json.loads(raw.decode("utf-8")))
    except (ValueError, RecursionError):
        raise SystemExit("Expected anonymous order revisions and audit reports") from None
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False).encode("utf-8") + b"\n")
