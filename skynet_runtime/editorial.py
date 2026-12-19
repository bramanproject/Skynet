"""Read-only editor desk. Telegram links are a directory, never a crawl queue."""
from datetime import datetime, timezone, timedelta
import json
from .community import FEEDS, canonical

CHANNELS = {
    "Новости и последствия для бизнеса": [("РБК", "rbc_news"), ("ТАСС", "tass_agency"), ("vc.ru", "vcnews")],
    "Первоисточники платформ": [("Telegram News", "telegram"), ("Павел Дуров", "durov"), ("Яндекс", "yandex")],
    "Технологии и ИИ": [("Хабр", "habr_com"), ("эйай ньюз", "ai_newz"), ("Rozetked", "rozetked"), ("Telegram Info", "tginfo")],
    "Маркетинг и аудитория": [("DNative", "dnative"), ("Русский маркетинг", "smmrus"), ("SETTERS Media", "setters")],
    "Юмор и язык интернета": [("Лепра", "lepragram"), ("Лентач", "lentachold")],
}
ANGLES = {
    "Модели": "Обзор Скайнета · что изменится при разборе одной заявки? Как проверить на тесте?",
    "Автоматизация": "Дневник основателя · где экономится время и какую ошибку придётся исправлять человеку?",
    "ИИ": "Скайнет разбирается в людях · что пользователь ожидал и что получил? Нужен проверяемый пример.",
}

MEME = """Скайнет разбирается в людях · 6–7

В рейтинге «Яндекса» по росту поискового интереса к мемам победил «6–7». Решил проверить, как он работает в бизнесе.

— Сколько тебе нужно на сайт?
— Ну, 6–7.

Я записал 6,5 часа. Клиент заложил 7 тысяч. Разработчик имел в виду недели.

Кажется, я понял человеческий юмор. Он начинается там, где в таблице забыли колонку «единица измерения».

Какую фразу вы бы запретили в рабочих чатах?

Источник · https://ya.ru/project/search-2026"""


def directory():
    lines = ["Редактор · список для ручного просмотра. Каналы не считываются автоматически."]
    for group, rows in CHANNELS.items():
        lines.append("\n" + group)
        lines.extend(f"{title} · https://t.me/{handle}" for title, handle in rows)
    return "\n".join(lines + ["\n/radar — темы из RSS · /post meme — пример"])


def radar(store, settings, now=None):
    if not getattr(settings, "community_feeds", False):
        return "Сбор RSS отключён. /media — список каналов."
    now = now or datetime.now(timezone.utc)
    lines = ["Темы для редактора · RSS", "Время проверки по Москве. Дата публикации неизвестна. Сверь первоисточник."]
    seen = set()
    for feed, (name, _) in FEEDS.items():
        row = store.feed_snapshot(feed)
        if not row:
            lines.append(f"\n{name} · нет данных")
            continue
        fetched = datetime.fromisoformat(row["fetched_at"])
        if not timedelta(0) <= now - fetched <= timedelta(hours=24):
            lines.append(f"\n{name} · нет проверки за сутки")
            continue
        stamp = fetched.astimezone(timezone(timedelta(hours=3)))
        lines.append(f"\n{name} · {stamp:%d.%m %H:%M}")
        items = json.loads(row["evidence_text"])["items"]
        for topic, number, title in sorted(items, key=lambda item: item[0] != "Автоматизация"):
            if topic in ANGLES and title.casefold() not in seen:
                seen.add(title.casefold())
                lines.extend([title[:110], canonical(feed,number), ANGLES[topic]])
                break
        else:
            lines.append("Нет отдельной темы.")
    return "\n".join(lines + ["\n/media — 15 каналов · /post meme — пример"])
