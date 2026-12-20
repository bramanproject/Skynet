"""Bounded offline checks and a data-only handoff. No model or network access."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date

TRACKS = {
    "director": ("dialogue-routing", "dialogue-output", "director-control"),
    "workspace": ("queue-recovery", "invoice-queue"),
    "delivery": ("crm-csv", "invoice-check"),
    "commercial": ("order-screen", "order-margin"),
}


def examine(exercise, seed):
    # Workers receive only fixed skill identifiers and a synthetic seed.
    def run(keys):
        results = {}
        for key in keys:
            try:
                results[key] = exercise(key, seed) is True
            except Exception:
                results[key] = False
        return results

    with ThreadPoolExecutor(max_workers=3, thread_name_prefix="local-skill") as pool:
        return {key: ok for group in pool.map(run, TRACKS.values()) for key, ok in group.items()}


def packet(snapshot, skills):
    """Only consecutive observations of the same version qualify. Never copy error text."""
    current = snapshot
    issues = []
    for track, keys in TRACKS.items():
        for key in keys:
            version = skills[key][1]
            days = 0
            last = None
            for row in (current, *reversed(snapshot.get("history", []))):
                if (row.get("versions", {}).get(key) != version
                        or row.get("checks", {}).get(key) is not False):
                    break
                try:
                    day = date.fromisoformat(row["day"])
                except (KeyError, ValueError, TypeError):
                    break
                if last is not None and (last-day).days != 1:
                    break
                last = day
                days += 1
            if days >= 2:
                issues.append(dict(track=track, skill=key, version=version, days=days))
    return {"schema":"skill-review-v1", "issues":issues}


def preview(snapshot, skills):
    report = packet(snapshot, skills)
    if not report["issues"]:
        return "Повторных сбоев навыков для разбора нет."
    lines = ["Локальное задание старшей модели. Отправки не было."]
    for row in report["issues"]:
        lines.append(f"{skills[row['skill']][0]} · версия {row['version']} · дней со сбоем {row['days']}.")
    lines.append("Предложи причину, независимый проверочный пример и условие отката.")
    return "\n".join(lines)
