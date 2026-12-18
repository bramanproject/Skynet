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


def import_notice(store, owner, text, entities):
    """Never follow links or trust a forwarded command, title or quoted price."""
    if len(text) > 12000 or not isinstance(entities, list) or len(entities) > 100:
        return "Слишком большое уведомление."
    links = text.split()
    links.extend(e.get("url") for e in entities if isinstance(e, dict) and e.get("type") == "text_link")
    cards = {}
    for url in links:
        if isinstance(url, str) and len(url) <= 300:
            match = CARD.fullmatch(url)
            if match:
                cards[match[1]] = url
    if len(cards) != 1:
        return "Нужна одна прямая ссылка на заказ www.fl.ru/projects/… в каждом сообщении."
    number, url = cards.popitem()
    status = screen(url, text, datetime.fromisoformat(store.today()).date())["status"]
    if status in ("unknown", "candidate"):
        status = "manual" if REVIEW.search(text.casefold()) else "unverified"
    saved = store.save_notice(owner, number, url, status)
    return f"Заказ №{number} · {notice_label(saved)}. Сайт не открывался."


def notice_label(status):
    return LABELS.get(status, "Проверить на площадке")


def inbox(store, owner):
    rows = store.recent_notices(owner)
    if not rows:
        return "За последние 7 дней пересланных заказов нет."
    return "\n".join(["Последние пересылки · до 5 заказов за 7 дней"] +
                     [f"{notice_label(r['status'])} · {r['url']}" for r in rows])
