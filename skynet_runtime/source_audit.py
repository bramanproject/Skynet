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


LOSS_LABELS = {
    "duplicate": "дубли", "fields": "ошибки полей", "kind": "тип занятости или формат работы",
    "region": "регион", "policy": "ограничения содержания", "other": "прочие причины",
}


def losses(fresh, outcomes, signals):
    """One reason per fresh ID. Duplicates invalidate even previously accepted IDs."""
    counts = {}
    for key in fresh:
        reason = outcomes.get(key)
        if reason != "duplicate" and key in signals:
            continue
        if reason not in LOSS_LABELS:
            # An observation can be rejected independently of the sales topic test.
            reason = "other"
        counts[reason] = counts.get(reason, 0) + 1
    return counts


def _valid_counts(counts):
    return (isinstance(counts, dict) and counts.keys() <= LOSS_LABELS.keys()
            and all(type(n) is int and n > 0 for n in counts.values()))


def validated_losses(stats, excluded):
    counts = stats.get("losses")
    if not _valid_counts(counts) or sum(counts.values()) != excluded:
        return {}
    return counts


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
        from .source_history import remember
        remember(state, stamp)
        reason = classify(state, stamp)
        state["project_checks"] = history[-1:] + [[stamp, reason]]
        # A workshop tick can miss more than the two retained observations.
        if reason == "ready":
            state["last_project_ready"] = stamp
        # Persist only verified aggregates, never raw data. A failed attempt
        # or a clean snapshot breaks the streak even across restarts.
        row = [stamp, []]
        if reason in {"ready", "excluded"}:
            stats = state["stats"]
            excluded = stats["fresh"] - len(state["signals"])
            counts = validated_losses(stats, excluded)
            if counts:
                row = [stamp, sorted(counts), stats["fresh"], counts.copy()]
        state["loss_checks"] = state.get("loss_checks", [])[-1:] + [row]


def _loss_totals(row):
    """Old snapshots have category names only. Never infer their denominator."""
    if len(row) != 4:
        return {}
    _, categories, fresh, counts = row
    if (type(fresh) is not int or fresh <= 0 or not _valid_counts(counts)
            or sorted(counts) != categories or sum(counts.values()) > fresh):
        return {}
    return {k: (n, fresh) for k, n in counts.items()}


def trend(state, reason):
    history = state.get("project_checks", [])
    if len(history) != 2 or history[-1] != [state.get("attempt"), reason]:
        return ""
    losses = state.get("loss_checks", [])
    if (len(losses) == 2 and history[0][0] < history[1][0]
            and [row[0] for row in losses] == [row[0] for row in history]
            and losses[0][1] and losses[1][1]):
        before, after = map(_loss_totals, losses)
        repeated = []
        for key, label in LOSS_LABELS.items():
            if key not in losses[0][1] or key not in losses[1][1]:
                continue
            if before and after:
                old, old_total = before[key]
                new, new_total = after[key]
                label += f" {old}/{old_total} → {new}/{new_total}"
                if 2 * old > old_total and 2 * new > new_total:
                    label += " — больше половины в обеих проверках"
            repeated.append(label)
        if repeated:
            return "Повторная причина — " + ", ".join(repeated)
        return "причины изменились"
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
        change = data.get("project_trend", {}).get(feed)
        line = f"{FEEDS[feed][0]} · {LABELS[reason]}" + (f" ({change})" if change else "")
        counts = data.get("project_flow", {}).get(feed)
        if counts and (counts["expired"] or counts["excluded"]):
            line += (f". Не вошло при чтении {counts['excluded']}, истёк срок {counts['expired']}, "
                     f"доступно {counts['active']}")
        reasons = data.get("project_losses", {}).get(feed, {})
        if reasons:
            line += ". При чтении — " + ", ".join(
                f"{label} {reasons[k]}" for k,label in LOSS_LABELS.items() if k in reasons)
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
