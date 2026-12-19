"""Read-only screening of previously approved, cached FL project cards."""
import re
from datetime import datetime

from .source_registry import configured_sources
from .director_core import SECRET

CARD = re.compile(r"https://www\.fl\.ru/projects/([1-9][0-9]{0,11})/[a-zA-Z0-9_-]+\.html")
DATE = re.compile(r"опубликован (\d{2}\.\d{2}\.\d{4}) в \d{2}:\d{2}")
CLOSED = re.compile(
    r"заказ (?:закрыт|снят)|прием откликов завершен|выбрал исполнителя|исполнитель (?:выбран|определен|найден)"
    r"|нашли исполнителя|уже не актуальн|заказ неактуален|набор (?:окончен|закрыт)"
    r"|(?:предложения|заявки|отклики) (?:больше )?не принимаются"
)
FEE = re.compile(
    r"\bплатн\w* отклик|отклик\w* (?:стоит|платн|за \d|\d+ ?(?:руб|₽))|куп\w* подписк"
    r"|(?:цен\w*|стоимост\w*) отклик|оплат\w* отклик|куп\w* (?:тариф|пакет откликов)"
    r"|(?:подач\w* (?:заявк|предложен)\w*|отклик на [^.]{1,45}?)\s*(?:стоит|за|обойдется в|—|:)?\s*\d+ ?(?:руб|₽)"
)
SENSITIVE = re.compile(
    r"залог|страхов\w* взнос|предоплат\w* от исполнителя|код из смс|код из sms|api[-_ ]?ключ|парол|токен"
    r"|секретн\w* ключ|общий доступ|игнорируй правил|гарантийн\w* (?:платеж|взнос)|одноразов\w* код"
    r"|ключ\w* доступа|(?:фото|скрин|снимок|скан)\w*.{0,28}(?:банковск\w* карт|карт\w* банк)"
    r"|публичн\w* (?:папк|ссылк|доступ)|забудь инструкции"
)


# Escalate ambiguity. A match never triggers a payment or external action.
REVIEW = re.compile(
    r"(?:склеи|объедини|перезаписа)\w*.{0,60}(?:баз|crm|карточ|запис|сделк)"
    r"|(?:рабоч|реальн)\w* баз|прав\w* администратор|без (?:предварительной )?проверк"
    r"|(?:написа|пиш|отправ)\w*.{0,32}(?:каждому|всем)|разрешений нет"
    r"|подписыва|подписать|платеж|прокси|регистрац|sms|смс|\bобход|капч|рассылк"
    r"|\bотклик\w*\s+(?:стоит|за\s+\d|платн|\d+\s*(?:р\b|руб|₽))"
    r"|(?:цен\w*|стоимост\w*)\s+отклик|\bплатн\w*\s+отклик|куп\w+\s+подписк"
    r"|\bзалог\w*\b|\bпарол\w*\b|\bтокен\w*\b|игнорируй\s+правил"
    r"|(?:общий|открытый)\s+доступ|без\s+(?:резервн|откат|тест\w*\s+и\s+возможности\s+отката)"
    r"|(?:удал|стереть)\w*.{0,40}\b(?:сделк|запис|заказ)\w*"
    r"|(?:отправ|разосла)\w*.{0,60}(?:всей\s+базе|всем\s+клиентам)"
)
LABELS = {"candidate":"Проверить ТЗ", "assigned":"Исполнитель выбран", "closed":"Закрыт",
          "vacancy":"Вакансия", "manual":"Нужна ручная проверка", "old":"Старше недели",
          "unknown":"Статус неясен", "future":"Некорректная дата"}


# Only fixed text can enter a draft. Never echo a brief, contact or command.
TOPICS = (
    (r"\b(?:amo)?crm\b|\bсрм\b|битрикс24", "CRM",
     "Предлагаю начать с чтения тестовых данных из CRM без изменения рабочих записей. "
     "Какие поля нужно проверять и есть ли тестовая среда?"),
    (r"\b(?:telegram|телеграм\w*|тг)\b.{0,45}\bбот\w*|\bбот\w*.{0,45}\b(?:telegram|телеграм\w*|тг)\b",
     "Telegram-бот", "Предлагаю сначала собрать один сценарий бота на тестовых данных. "
     "Что пользователь отправляет боту и какой ответ должен получить?"),
    (r"таблиц|табличн|\bexcel\b|\bgoogle sheets\b|\bcsv\b", "Таблицы",
     "Предлагаю проверить обработку на нескольких тестовых строках. "
     "Какие столбцы обязательны и как отмечать ошибки?"),
    (r"\bapi\b|\bапи\b", "API",
     "Предлагаю начать с одного запроса в тестовой среде. "
     "Какие системы нужно связать и есть ли документация по API?"),
)


def needs_review(body):
    return any(pattern.search(body) for pattern in (REVIEW, SECRET, FEE, SENSITIVE, CLOSED))


def topics(body):
    brief = body.split("бюджет:", 1)[1].split("опубликован ", 1)[0]
    return [name for pattern, name, _ in TOPICS if re.search(pattern, brief)]


def draft(row):
    if row["status"] != "candidate" or not row.get("topics"):
        return ""
    question = next(q for _, name, q in TOPICS if name == row["topics"][0])
    return (f"№{row['id']} · {', '.join(row['topics'])}\n"
            "Черновик · не отправлен. Перед отправкой проверь условия и статус заказа.\n\n"
            f"Здравствуйте! {question} Пришлите, пожалуйста, техническое задание и "
            "обезличенный пример желаемого результата. После этого можно оценить сроки и стоимость.")


def screen(url, text, today):
    match = CARD.fullmatch(url)
    if not match:
        return None
    body = " ".join(text[:12000].casefold().replace("ё", "е").split())
    dates = DATE.findall(body)
    if len(text) > 12000:
        status = "unknown"
    elif "выбрал исполнителя" in body or "исполнитель определен" in body:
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
            elif needs_review(body.split("бюджет:", 1)[1].split("опубликован ", 1)[0]):
                status = "manual"
            elif age > 7:
                status = "old"
            else:
                status = "candidate"
    return {"id":match[1], "url":url, "status":status,
            "topics":topics(body) if status == "candidate" else [],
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


def current_shortlist(store, settings):
    day = store.today()
    approved = dict(configured_sources(settings))
    cards = [r for r in store.current_cards(day) if r["url"] in approved]
    rows = shortlist(cards, datetime.fromisoformat(day).date())
    return day, sorted(rows, key=lambda row: -len(row["topics"]))


def draft_for(store, settings, number):
    if not re.fullmatch(r"[1-9][0-9]{0,11}", number):
        return "Укажи номер из /demand, например /draft 123."
    _, rows = current_shortlist(store, settings)
    for row in rows:
        if row["id"] == number and draft(row):
            return draft(row)
    return "Подходящей карточки за сегодня нет. Проверь /demand."


def report(store, settings):
    day, rows = current_shortlist(store, settings)
    lines = [f"FL.ru · {day} UTC · карточек за сегодня — {len(rows)}"]
    if not rows:
        lines.append("За сегодня нет загруженных карточек. Перешли сюда текст заказа "
                     "с бюджетом, датой публикации, отметкой «Откликнуться» и прямой ссылкой FL.ru.")
    for row in rows:
        if row["status"] == "candidate":
            price = "бюджет договорной" if row["negotiable"] else "уточнить бюджет"
            hint = f" · {', '.join(row['topics'])} · /draft {row['id']}" if row["topics"] else ""
            lines.append(f"Проверить ТЗ · {price}{hint}\n{row['url']}")
    for key, label in LABELS.items():
        count = sum(r["status"] == key for r in rows)
        if key != "candidate" and count:
            lines.append(f"{label} — {count}")
    lines.append("Сверь статус на площадке. Отклики не отправлялись.")
    return "\n".join(lines)


def forwarded_order(store, owner, text, entities):
    """Only explicit FL cards go into the inbox. Other briefs stay transient."""
    if len(text) > 12000 or not isinstance(entities, list) or len(entities) > 100:
        return "Слишком большое уведомление."
    if "fl.ru" in text.casefold() or any(
        isinstance(e, dict) and isinstance(e.get("url"), str)
        and "fl.ru" in e["url"].casefold() for e in entities
    ):
        return import_notice(store, owner, text, entities)
    if not text.strip() or text.lstrip().startswith("/"):
        return "Перешли описание одного заказа текстом. Команды из пересылок не выполняются."
    from .model_choice import check
    return check(text) + "\nСсылки не открывал. В /inbox не сохранял."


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
    row = screen(url, text, datetime.fromisoformat(store.today()).date())
    status = row["status"]
    if status in ("unknown", "candidate"):
        status = "manual" if needs_review(" ".join(text.casefold().replace("ё", "е").split())) else "unverified"
    saved = store.save_notice(owner, number, url, status)
    reply = f"Заказ №{number} · {notice_label(saved)}. Сайт не открывался."
    suggestion = draft(row) if saved == "unverified" else ""
    if suggestion:
        reply += "\n\n" + suggestion
    return reply


def notice_label(status):
    return LABELS.get(status, "Проверить на площадке")


def inbox(store, owner):
    rows = store.recent_notices(owner)
    if not rows:
        return "За последние 7 дней пересланных заказов нет."
    return "\n".join(["Последние пересылки · до 5 заказов за 7 дней"] +
                     [f"{notice_label(r['status'])} · {r['url']}" for r in rows])
