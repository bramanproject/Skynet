"""Diagnose the local project snapshots. No URLs, credentials or listing text as input."""
from datetime import datetime, timezone
import re

LABELS = {
    "blocked": "доступ остановлен",
    "running": "идёт чтение",
    "waiting": "ещё не проверяли",
    "format": "ошибка формата",
    "unavailable": "не удалось прочитать",
    "outdated": "нет актуального снимка",
    "incomplete": "неполные данные",
    "empty": "лента доступна, записей нет",
    "stale": "записи есть, свежих нет",
    "excluded": "свежие записи не попали в анализ при чтении",
    "expired": "у всех сохранённых карточек истёк срок",
    "ready": "есть проекты для анализа",
}


def classify(state, stamp):
    """Only a recent, successful, fully counted response can establish emptiness."""
    status = state.get("status")
    if state.get("blocked") or status == "blocked":
        return "blocked"
    if not status:
        return "waiting"
    if status == "running":
        return "running" if state.get("due", 0) > stamp else "outdated"
    if status != "ok":
        return "format" if status == "format" else "unavailable"
    if not 0 <= stamp - state.get("success", 0) < 10800:
        return "outdated"
    stats = state.get("stats", {})
    read, fresh = stats.get("read"), stats.get("fresh")
    if ("signals" not in state or type(read) is not int or type(fresh) is not int
            or not len(state["signals"]) <= fresh <= read):
        return "incomplete"
    if not read:
        return "empty"
    if not fresh:
        return "stale"
    if not state["signals"]:
        return "excluded"
    return "ready" if any(expiry > stamp for _, expiry, _ in state["signals"]) else "expired"


def record(state, stamp):
    """Called only by the collector while settling the matching attempt."""
    history = state.get("project_checks", [])
    if not history or history[-1][0] < stamp:
        state["project_checks"] = history[-1:] + [[stamp, classify(state, stamp)]]


def trend(state, reason):
    history = state.get("project_checks", [])
    if len(history) != 2 or history[-1] != [state.get("attempt"), reason]:
        return ""
    previous = history[0][1]
    if previous == reason:
        return "две проверки подряд"
    if previous in {"unavailable", "format"} and reason in {"ready","empty","stale","excluded","expired"}:
        return "чтение восстановлено"
    return "раньше — " + LABELS[previous]


def describe(data):
    from .market import FEEDS
    rows = data["project_health"]
    if not rows:
        return "Ленты разовых проектов отключены."
    lines = []
    for feed, reason in rows.items():
        change = data["project_trend"].get(feed)
        line = f"{FEEDS[feed][0]} · {LABELS[reason]}" + (f" ({change})" if change else "")
        counts = data["project_flow"].get(feed)
        if counts and (counts["expired"] or counts["excluded"]):
            line += (f". Не вошло при чтении {counts['excluded']}, истёк срок {counts['expired']}, "
                     f"доступно {counts['active']}")
        lines.append(line)
    return "\n".join(lines)


def requested(text):
    """Preload explicit requests even if the model does not select a tool."""
    return bool(re.match(r"\s*(?:(?:пожалуйста|скайнет|skynet|сейчас)[ ,]+){0,2}"
                          r"(?:проверь|протестируй|проведи диагностику|разбери)\b"
                          r"[^.!?\n]{0,55}\b(?:источник\w*|лент[уы]|поиск заказов|сбор заказов)\b",
                          text, re.I))


def run(store, settings, owner, *, now=None):
    from . import engineering, ideas
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError
    if store.is_paused():
        raise RuntimeError("Paused")
    now = now or datetime.now(timezone.utc)
    data = ideas.evaluate(store, settings, now)
    lines = ["Диагностика разовых проектов · " + now.strftime("%d.%m %H:%M UTC"),
             describe(data)]
    if not data["project_health"]:
        return "\n".join(lines)
    lines.append(f"На актуальных снимках при чтении свежих записей {data['project_fresh']}. "
                 f"Сейчас уникальных проектов для анализа {data['projects']}. "
                 f"Вакансий отдельно {data['contracts']}.")
    total = 0
    failures = []
    for feed in data["project_health"]:
        for case in engineering.CASES:
            total += 1
            try:
                engineering.probe(feed, case)
            except Exception:
                # Include only fixed case names, never exception strings or external data.
                failures.append(f"{feed}/{case}")
    lines.append(f"Учебные тесты чтения и отбора · пройдено {total-len(failures)}/{total}.")
    if failures:
        lines.append("Сбои — " + ", ".join(failures))
    lines.append("Использованы сохранённые снимки. Запросов на площадки не было.")
    return "\n".join(lines)
