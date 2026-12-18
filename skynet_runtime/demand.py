"""Read-only screening of previously approved, cached FL project cards."""
import re
from datetime import datetime

from .source_registry import configured_sources

CARD = re.compile(r"https://www\.fl\.ru/projects/([1-9][0-9]{0,11})/[a-zA-Z0-9_-]+\.html")
DATE = re.compile(r"опубликован (\d{2}\.\d{2}\.\d{4}) в \d{2}:\d{2}")
REVIEW = re.compile(r"подписыва|подписать|платеж|прокси|регистрац|sms|смс|\bобход|капч|рассылк")
LABELS = {"candidate":"Проверить ТЗ", "assigned":"Исполнитель выбран", "closed":"Закрыт",
          "vacancy":"Вакансия", "manual":"Нужна ручная проверка", "old":"Старше недели",
          "unknown":"Статус неясен", "future":"Некорректная дата"}


def screen(url, text, today):
    match = CARD.fullmatch(url)
    if not match:
        return None
    body = " ".join(text[:12000].casefold().replace("ё", "е").split())
    dates = DATE.findall(body)
    if "выбрал исполнителя" in body or "исполнитель определен" in body:
        status = "assigned"
    elif "заказ закрыт" in body or "заказ снят" in body or "прием откликов завершен" in body:
        status = "closed"
    elif "создать вакансию" in body or "условия вакансии" in body:
        status = "vacancy"
    elif (len(dates) != 1 or not re.search(r"опубликован .{0,160}откликнуться", body)
          or body.count("бюджет:") != 1):
        status = "unknown"
    else:
        try:
            age = (today - datetime.strptime(dates[0], "%d.%m.%Y").date()).days
        except ValueError:
            status = "unknown"
        else:
            if age < 0:
                status = "future"
            elif REVIEW.search(body.split("бюджет:", 1)[1].split("опубликован ", 1)[0]):
                status = "manual"
            elif age > 7:
                status = "old"
            else:
                status = "candidate"
    return {"id":match[1], "url":url, "status":status,
            "negotiable":"бюджет: по договоренности" in body}


def shortlist(cards, today):
    unique = {}
    for card in cards:
        row = screen(card["url"], card["text"], today)
        if row is None:
            continue
        # Any exclusion overrides a candidate when two slugs refer to one order.
        if row["id"] not in unique or row["status"] != "candidate":
            unique[row["id"]] = row
    return list(unique.values())


def report(store, settings):
    day = store.today()
    approved = dict(configured_sources(settings))
    cards = [r for r in store.current_cards(day) if r["url"] in approved]
    rows = shortlist(cards, datetime.fromisoformat(day).date())
    lines = [f"FL.ru · {day} UTC · карточек за сегодня — {len(rows)}"]
    for row in rows:
        if row["status"] == "candidate":
            price = "бюджет договорной" if row["negotiable"] else "уточнить бюджет"
            lines.append(f"Проверить ТЗ · {price}\n{row['url']}")
    for key, label in LABELS.items():
        count = sum(r["status"] == key for r in rows)
        if key != "candidate" and count:
            lines.append(f"{label} — {count}")
    lines.append("Сверь статус на площадке. Отклики не отправлялись.")
    return "\n".join(lines)
