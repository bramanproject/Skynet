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
        lines.append("Посмотреть отбор карточек FL.ru — /demand")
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
