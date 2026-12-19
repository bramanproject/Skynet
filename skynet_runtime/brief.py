"""Private, model-independent activity summary. No message bodies in reports."""
from datetime import datetime, timedelta, timezone

MSK = timezone(timedelta(hours=3))


def summary(store, owner, end):
    end = end.astimezone(timezone.utc)
    start = end - timedelta(days=1)
    stats = store.activity_counts(owner, start.isoformat(), end.isoformat())
    if not any(stats.values()):
        return ""
    lines = [f"Skynet · 24 часа до {end.astimezone(MSK):%d.%m %H:%M} МСК"]
    if stats["received"]:
        lines.append(f"Новых пересланных заказов — {stats['received']} · /inbox")
        lines.append(f"Из них требуют сверки на площадке — {stats['review']}")
    if stats["done"] or stats["failed"]:
        lines.append(f"Твои задачи · выполнено {stats['done']}, с ошибкой {stats['failed']} · /tasks")
    if stats["collected"] or stats["source_failed"]:
        lines.append(f"Страницы · получено {stats['collected']}, ошибок {stats['source_failed']} · /sources")
    if stats["failed"] or stats["source_failed"]:
        lines.append("Сначала проверь ошибки в соответствующем разделе.")
    elif stats["review"]:
        lines.append("Проверь статус заказа и цену отклика на площадке.")
    elif stats["collected"]:
        lines.append("Инструменты — /tools · отбор заказов FL.ru — /demand")
    return "\n".join(lines)


def schedule_briefs(store, settings, now):
    if not settings.telegram_ready or store.is_paused():
        return
    local = now.astimezone(MSK)
    if local.hour != 20:
        return
    end = local.replace(minute=0, second=0, microsecond=0)
    for owner in settings.telegram_allowed_user_ids:
        if store.brief_enabled(owner) and summary(store, owner, end):
            store.enqueue("owner_brief", {"telegram_user_id": owner, "telegram_chat_id": owner,
                          "end": end.isoformat()}, lane="operations", priority=150,
                          idempotency_key=f"owner-brief:{owner}:{end.date()}")


def run_brief(store, settings, job):
    owner = job["owner_telegram_user_id"]
    end = datetime.fromisoformat(job["payload"]["end"])
    now = datetime.now(timezone.utc)
    if (owner not in settings.telegram_allowed_user_ids or not store.brief_enabled(owner)
            or not end <= now < end + timedelta(hours=1)):
        return ""
    return summary(store, owner, end)


def progress(store, settings, owner):
    """Owner-only snapshot. A finished task is not a sale."""
    data = store.owner_progress(owner)
    lines = ["Skynet · задачи личного пульта за всё время"]
    for status, label in (("done", "Готово"), ("running", "В работе"),
                          ("queued", "В очереди"), ("failed", "С ошибкой"),
                          ("dead_letter", "Остановлены после сбоя"), ("cancelled", "Отменены")):
        total, ids = data.get(status, (0, []))
        examples = " · последние " + ", ".join(f"#{n}" for n in ids) if ids else ""
        lines.append(f"{label} — {total}{examples}")
    lines.append("Запуск новых задач на паузе" if store.is_paused() else "Запуск задач разрешён")
    lines.append("Источников на сервере — " + str(store.source_report()["active"]))
    from .direct_chat import ready
    if ready(settings) and store.chat_access(owner):
        lines.append("Личный диалог DeepSeek включён. Фоновые вызовы ИИ выключены.")
    else:
        lines.append("Платная модель настроена" if settings.funded_model_ready else "Платный ИИ выключен")
    from .market import enabled, overview
    if enabled(settings):
        _, rows, stopped = overview(store,settings,owner,datetime.now(timezone.utc))
        lines.append("Поиск остановлен. /work" if stopped else f"В отборе за 48 часов — {len(rows)}. /work")
    lines.append("Поиск ChatGPT ведётся отдельно. Здесь нет его результатов.")
    if data.get("failed") or data.get("dead_letter"):
        lines.append("Проверь сбои через /tasks и /result с номером задачи.")
    else:
        lines.append("Подробности — /tasks · сводка за сутки — /brief")
    return "\n".join(lines)
