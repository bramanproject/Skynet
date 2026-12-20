"""Local company review. No messaging, payment or inference dependencies."""
from datetime import datetime, timedelta, timezone
from .demand import current_shortlist


def review(store, settings, owner, now):
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError("Owner required")
    end = now.astimezone(timezone.utc)
    activity = store.activity_counts(owner, (end-timedelta(days=1)).isoformat(),end.isoformat())
    _, cards = current_shortlist(store, settings)
    candidates = [r for r in cards if r["status"] == "candidate" and r["topics"]]
    active = store.source_report()["active"]
    pending = sum(x["count"] for x in store.company_overview()["investments"] if x["status"]=="proposed")
    cash = store.financial_summary("RUB")
    lines = ["Skynet · план работы", f"Карточек за сегодня по UTC — {len(cards)}. По профилю — {len(candidates)}.",
             f"Новых пересылок за сутки — {activity['received']}. Предложений на рассмотрении — {pending}."]
    from .market import enabled, overview, daily_stats
    from .market_window import headline
    market = enabled(settings)
    if market:
        headlines, matches, stopped = overview(store, settings, owner, now)
        lines[1] = f"Отдельная проверка полных карточек FL.ru за сегодня по UTC — {len(cards)}."
        lines.append(f"Автопоиск · в отборе {len(matches)} за 48 часов. Заказы — /work. Предложения — /sales.")
        lines.append(headline(daily_stats(store,settings,now)))
        lines.extend(headlines)
        from . import ideas
        data = ideas.evaluate(store,settings,now)
        lines.append(f"Гипотезы /ideas · проверено карточек {data['examined']}. "+ideas.recommendation(data))
        from .work_probe import overview as probe_overview
        checks = probe_overview(store,settings,owner,now)
        if checks:
            lines.append(checks)
    if store.is_paused():
        action = "Запуск задач на паузе. Проверь очередь перед возобновлением."
    elif candidates:
        top = candidates[0]
        action = (f"Разобрать заказ №{top['id']} ({', '.join(top['topics'])}). "
                  "Выделить повторяемую задачу и проверить, можно ли решить её без менеджера.")
    elif market and matches:
        number, row = matches[0]
        action = f"Проверить спрос на самостоятельную утилиту по {row['topics'][0]}. Черновик — /work {number}."
    elif activity["review"]:
        action = "Сверить пересланные заказы с площадкой. Выделить повторяющиеся задачи для веб-утилит."
    elif activity["source_failed"] or activity["failed"]:
        action = "Разобрать сбои за сутки до повторного запуска. Проверить, не было ли списания."
    elif market:
        action = ("Проверить доступ к RSS. Автопоиск остановлен." if stopped else
                  "Продолжать поиск. Причины отсева по каждой площадке — /screening.")
    elif getattr(settings, "community_feeds", False) and not settings.evidence_sources:
        action = ("На сервере подключены только ленты инструментов. Оцени находки в /tools. "
                  "Заказы ищутся отдельно в ChatGPT.")
    elif not active:
        action = ("На сервере нет активных источников. Проверить результаты отдельного поиска "
                  "в ChatGPT и отобрать один заказ с понятным первым этапом.")
    else:
        action = "Проверить свежесть источников и наличие открытых заказов по профилю."
    from .learning import priority
    from .agenda import heading
    agenda = heading()
    if agenda:
        lines.append(agenda)
    from .owner_plan import current, ordered
    queue = ordered(current())
    if queue:
        lines.append("План владельца · "+queue[0]["title"]+" · /agenda")
    skill = priority(store)
    if skill:
        lines.append(skill)
    lines.append(("По заказам — " if skill else "Приоритет — ") + action)
    if cash["pending_entries"]:
        lines.append(f"Проверить неподтверждённые записи в рублях — {cash['pending_entries']}.")
    if not cash["confirmed_inflows_minor"]:
        lines.append("Подтверждённых поступлений в рублях в учёте нет.")
    lines.append("Это рекомендации по данным сервера. Ничего не отправлено клиентам.")
    return "\n".join(lines)


def daily_review(store, settings, now):
    if store.is_paused():
        return
    day = now.astimezone(timezone.utc).date().isoformat()
    updated = False
    for owner in settings.telegram_allowed_user_ids:
        if store.latest_review(owner).get("day") != day:
            store.save_review(owner, day, review(store, settings, owner, now))
            updated = True
    return updated


def snapshot(store, settings, owner, now):
    plan = review(store, settings, owner, now)
    jobs = store.owner_progress(owner)
    cash = store.financial_summary("RUB")
    def count(state):
        return jobs.get(state, (0, []))[0]
    def amount(key):
        from decimal import Decimal
        return f"{Decimal(cash[key]) / 100:.2f} ₽"
    return ("Skynet · дела компании\n"
            f"Задачи пульта за всё время · готово {count('done')}, в работе {count('running')}, "
            f"в очереди {count('queued')}, сбои {count('failed') + count('dead_letter')}.\n"
            f"По учёту за всё время · поступило {amount('confirmed_inflows_minor')}, "
            f"расходы {amount('confirmed_outflows_minor')}.\n"
            + plan + "\nОтдельный поиск ChatGPT в цифры не входит.")


def estimate(phrase):
    import re
    from decimal import Decimal, ROUND_HALF_UP
    match = re.fullmatch(r"заказ ([0-9]{1,9})[ ₽]*, комиссия ([0-9]{1,3}(?:[.,][0-9]{1,2})?)%, расходы ([0-9]{1,9})[ ₽]*", phrase)
    if not match:
        return None
    price, rate, costs = (Decimal(n.replace(",", ".")) for n in match.groups())
    if not price or rate > 100:
        return "Проверь цену заказа и комиссию от 0 до 100%."
    fee = (price * rate / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    net = price - fee - costs
    label = "Убыток" if net < 0 else "Останется до налогов"
    return (f"Комиссия {fee:.2f} ₽ · расходы {costs:.2f} ₽.\n"
            f"{label} — {abs(net):.2f} ₽.\nРасчёт без записи в учёт.")


def operations(store, settings, owner, now):
    """Private server evidence only. No provider calls, posts or account checks."""
    import os
    from .community import FEEDS
    from .quality import brief
    from .diary import SERIES
    from .direct_chat import ready
    from .source_registry import configured_sources

    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError("Owner required")
    sources = dict(configured_sources(settings))
    feeds = [url for url in sources if url in FEEDS]
    current = 0
    for url in feeds:
        row = store.feed_snapshot(url)
        if row:
            age = now - datetime.fromisoformat(row["fetched_at"])
            current += int(timedelta(0) <= age <= timedelta(hours=24))
    if ready(settings) and store.chat_access(owner):
        ai = "DeepSeek разрешён в личном пульте, состояние и лимиты — /ai"
    elif settings.funded_model_ready:
        ai = "платная модель настроена, доступность API не проверялась"
    else:
        ai = "только локальные правила"
    channel = ("параметры есть, права проверь через /channel"
               if os.getenv("SKYNET_PUBLISHER_TOKEN") and os.getenv("SKYNET_CHANNEL_ID")
               else "публикация не настроена")
    metrics = store.diary_counts(owner)
    results = "замеров нет"
    if metrics:
        _, leads, qualified, paid = map(sum, zip(*metrics.values()))
        results = f"по ручным данным обращений {leads}, целевых {qualified}, оплативших {paid}"
    return "\n".join([
        snapshot(store, settings, owner, now),
        "",
        "Работа сервера · " + ("пауза новых задач" if store.is_paused() else "очередь включена"),
        f"ИИ · {ai}. Gemini не подключён.",
        brief(store, owner),
        f"Сбор страниц вне RSS · настроено {len(sources)-len(feeds)}. Проверка — /sources.",
        f"Редакция · за 24 часа обновлено лент {current} из {len(feeds)}. Выпусков в серии {len(SERIES)}.",
        f"Канал · {channel}. Автопубликаций нет.",
        f"Воронка · {results}.",
        "Браузер · только учебная проверка в GitHub. На сервере не запущен.",
        "Внешние расписания и состояние GitHub здесь не проверяются.",
    ])
