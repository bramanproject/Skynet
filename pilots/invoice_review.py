"""Offline invoice reconciliation for one agreed CSV layout. Never authorises payment."""
import csv
import io
import json
import re
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP, localcontext

COLUMNS = ("sku","unit","qty","price","amount")
CENT = Decimal("0.01")
LABELS = {"field":"формат числа", "identity":"нет кода или единицы",
          "math":"не сходится произведение", "repeat":"возможный повтор позиции",
          "range":"цена вне заданного диапазона", "unknown":"нет ориентира для товара и единицы"}
SAMPLE = """sku;unit;qty;price;amount
A001;кг;1;57000;57000
B002;шт;3;120;350
C003;м;2,5;40;100
C003;м;2,5;40;100
D004;м;6;15;90
"""
# Example thresholds are invented for QA, never market data.
SAMPLE_RANGES = {("A001","кг"):("40","90"), ("B002","шт"):("110","125"),
                 ("C003","м"):("35","50"), ("D004","м"):("12","18")}


def extract(raw):
    """Retain original field values in memory, separate from canonical values."""
    if not isinstance(raw, bytes) or len(raw)>1024*1024 or b"\x00" in raw:
        raise ValueError("Expected bounded UTF-8 CSV")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"),newline=""),delimiter=";",strict=True)
    if next(reader,None)!=list(COLUMNS):
        raise ValueError("Unexpected invoice columns")
    result = []
    for n,row in enumerate(reader,1):
        if n>500 or len(row)!=len(COLUMNS) or any(len(field)>120 for field in row):
            raise ValueError("Invalid invoice record")
        result.append(dict(zip(COLUMNS,row)))
    if not result:
        raise ValueError("Empty invoice")
    return result


def number(text, places=2):
    if not isinstance(text,str) or len(text)>32:
        return None
    text = text.strip()
    if not re.fullmatch(r"(?:[0-9]{1,12}|[0-9]{1,3}(?:[ \u00a0\u202f][0-9]{3}){1,3})(?:[.,][0-9]{1,"+str(places)+"})?",text):
        return None
    return Decimal("".join(text.split()).replace(",","."))


def normalize(record):
    return (record["sku"].strip(),record["unit"].strip().casefold(),
            number(record["qty"],3),number(record["price"]),number(record["amount"]))


def reconcile(raw, declared, ranges):
    """One currency, unit prices include any tax. Review only, never merge lines."""
    total = number(declared)
    if total is None:
        raise ValueError("Invalid declared amount")
    bands = {}
    for key,(low,high) in ranges.items():
        low,high = number(low),number(high)
        if low is None or high is None or high<low:
            raise ValueError("Invalid reference range")
        bands[key] = low,high
    original = extract(raw)
    values = list(map(normalize,original))
    occurrences = Counter(values)
    checks = []
    with localcontext() as ctx:
        ctx.prec = 36
        for n, row in enumerate(values,1):
            sku,unit,qty,price,amount = row
            flags = []
            if not sku or not unit:
                flags.append("identity")
            if qty is None or qty==0 or price is None or amount is None:
                flags.append("field")
            elif (qty*price).quantize(CENT,rounding=ROUND_HALF_UP)!=amount:
                flags.append("math")
            if sku and unit and None not in row and occurrences[row]>1:
                flags.append("repeat")
            band = bands.get((sku,unit))
            if band is None:
                flags.append("unknown")
            elif price is not None and not band[0]<=price<=band[1]:
                flags.append("range")
            if flags:
                checks.append({"line":n,"flags":flags})
        if any(row[-1] is None for row in values):
            total_status = "unknown"
        else:
            total_status = "matches" if sum(row[-1] for row in values)==total else "mismatch"
    # No supplier names, field values, line text or recommendations to pay.
    return dict(records=len(values),review=checks,total_status=total_status)


def demo():
    report = reconcile(SAMPLE.encode(),"57650",SAMPLE_RANGES)
    status = {"matches":"сходится","mismatch":"не сходится","unknown":"не проверен"}
    lines = ["Сверка счёта · вымышленный пример",
             f"Строк {report['records']}, на проверку {len(report['review'])}.",
             "Итог по указанным суммам "+status[report["total_status"]]+"."]
    for row in report["review"]:
        lines.append(f"№{row['line']} · "+", ".join(LABELS[key] for key in row["flags"]))
    return "\n".join(lines+["Ценовые границы учебные. Ничего не исправлено. "
                             "Это пример для готовой таблицы. Распознавание сканов не подключено."])


if __name__=="__main__":
    print(json.dumps(reconcile(SAMPLE.encode(),"57650",SAMPLE_RANGES),ensure_ascii=False,indent=2))
