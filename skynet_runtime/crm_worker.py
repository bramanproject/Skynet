"""Owner-only, in-memory checks for small, anonymized CSV snippets."""
import csv
import io
from pathlib import Path

from pilots.crm_audit import audit

LABELS = {
    "email_missing": "Нет адреса",
    "email_format": "Неверный формат адреса",
    "email_repeated": "Повтор адреса",
    "amount_missing": "Нет суммы",
    "amount_invalid": "Проверь сумму",
}
HELP = ("Пришли одним сообщением /csv и со следующей строки таблицу до 4 000 символов. "
        "Замени настоящие адреса вымышленными, сохрани повторы. Без ключей и личных данных.\n"
        "/csv\nemail;amount\na@example.test;500\nb@example.test;\n"
        "Для примера напиши /csv demo. Для лишних колонок — /csv select и таблица с новой строки.")


def process(body, *, profile=0):
    if not body or len(body) > 4000:
        return HELP
    demo = body == "demo"
    if demo:
        raw = (Path(__file__).resolve().parents[1] / "pilots" / "crm_example.csv").read_bytes()
    else:
        raw = body.encode()
    try:
        message = io.StringIO(body, newline="")
        if message.readline().rstrip("\r\n") == "select":
            raw = select_columns(message.read().encode())
        elif profile:
            from .skill_cycle import normalize
            raw = normalize(raw,profile)
        rows = audit(raw).splitlines()[1:]
    except (ValueError, csv.Error):
        return HELP
    groups = {key: [] for key in LABELS}
    flagged = 0
    for row in rows:
        number, flags = row.split(";")
        if flags != "ok":
            flagged += 1
            for flag in flags.split("|"):
                groups[flag].append(number)
    lines = ["Учебный пример" if demo else "Проверка CRM",
             f"Строк данных — {len(rows)}. Проверить — {flagged}. Без замечаний — {len(rows)-flagged}.",
             "Нумерация с 1 без заголовка."]
    for key, numbers in groups.items():
        if numbers:
            lines.append(f"{LABELS[key]} — {', '.join(numbers)}.")
    if groups["email_repeated"]:
        lines.append("Сверь номера сделок перед объединением. У клиента может быть несколько покупок.")
    lines.append("Проверены формат адресов, повторы и положительные суммы. Исходные данные не изменены.")
    return "\n".join(lines)


def select_columns(raw):
    """Explicit projection only. Unknown columns remain local and are discarded."""
    from .skill_cycle import ALIAS
    if len(raw)>16384 or b"\0" in raw:
        raise ValueError
    stream = io.StringIO(raw.decode("utf-8-sig"), newline="")
    header = stream.readline()
    stream.seek(0)
    sep, = [s for s in (";",",","\t") if s in header]
    reader = csv.reader(stream, delimiter=sep, strict=True)
    names=[v.strip().casefold() for v in next(reader,[])]
    fields=[ALIAS.get(v,v) for v in names]
    if (not 2<=len(fields)<=32 or not all(fields) or len(fields)!=len(set(fields))
            or not {"email","amount"}.issubset(fields)):
        raise ValueError
    address,total=fields.index("email"),fields.index("amount")
    selected=io.StringIO(newline="")
    out=csv.writer(selected,delimiter=";")
    out.writerow(["email","amount"])
    for n,row in enumerate(reader,1):
        if len(row)!=len(fields) or n>500:
            raise ValueError
        out.writerow([row[address],row[total]])
    return selected.getvalue().encode()
