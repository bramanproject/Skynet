"""Owner-only, in-memory checks for small, anonymized CSV snippets."""
import csv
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
        "Для примера напиши /csv demo.")


def process(body, *, profile=0):
    if not body or len(body) > 4000:
        return HELP
    demo = body == "demo"
    if demo:
        raw = (Path(__file__).resolve().parents[1] / "pilots" / "crm_example.csv").read_bytes()
    else:
        raw = body.encode()
    try:
        if profile:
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
