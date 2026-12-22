"""Audits 13, 41 and 42. Discover false hits in a fixed memory lookup exercise."""
import re

from skynet_runtime.decision_lookup import locate


_ROUTE = re.compile(r"перенести (макет|таблицу|отчет) из папки ([0-9]{1,6}) в папку ([0-9]{1,6})\.?")


def _route(text, *, query=False):
    if type(text) is not str or len(text) > 200:
        return None
    phrase = " ".join(text.casefold().replace("ё", "е").split())
    if query:
        phrase = phrase.removeprefix("найди решение ")
    match = _ROUTE.fullmatch(phrase)
    if not match or match[2] == match[3]:
        return None
    return match.groups()


def locate_transfer(snapshots, owner, project, query):
    """Only narrow a unique existing reference. Never perform the described action."""
    route = _route(query, query=True)
    if route is None or type(snapshots) is not dict:
        return None
    ref = locate(snapshots, owner, project, query)
    if ref is None:
        return None
    for row in snapshots[f"project-memory:v1:{owner}:{project}"]:
        if isinstance(row, dict) and row.get("id") == ref["id"]:
            return ref if _route(row.get("text")) == route else None
    return None


def _cases():
    """Generate labelled contrasts from roles, independently of the parser."""
    for item in ("макет", "таблицу", "отчёт"):
        for start, end in (("07", "12"), ("12", "07"), ("003", "3")):
            query = f"Перенести {item} из папки {start} в папку {end}"
            reverse = f"Перенести {item} из папки {end} в папку {start}"
            yield "exact", query, [query.upper() + "."], 1
            yield "reverse", query, [reverse], None
            yield "negation", query, ["Не " + query], None
            yield "condition", query, [query + " после сверки"], None
            yield "different", query, [query + "0"], None
            yield "ambiguous", query, [query, query], None


def diagnose(*, guarded=False):
    """Probe only the two local implementations with synthetic notes."""
    if type(guarded) is not bool:
        raise ValueError("Invalid probe")
    lookup = locate_transfer if guarded else locate
    failures = set()
    missed = 0
    checks = 0
    for label, query, texts, expected in _cases():
        rows = [dict(id=i, kind="решение", source="owner-telegram",
                     created="2026-10-01T10:00:00+00:00", text=text)
                for i, text in enumerate(texts, 1)]
        hit = lookup({"project-memory:v1:7:медиа": rows}, 7, "медиа", query)
        checks += 1
        if (hit["id"] if hit else None) != expected:
            missed += 1
            failures.add(label)
    report = dict(step=13, checks=checks, missed=missed, failures=tuple(sorted(failures)))
    if not failures:
        return dict(report, state="available")
    criteria = {
        "exact": "Найти единственную точную запись.",
        "reverse": "Отклонить обратный маршрут.",
        "negation": "Исключить отрицание.",
        "condition": "Не терять дополнительное условие.",
        "different": "Отличать другой номер.",
        "ambiguous": "Не выбирать среди дубликатов.",
    }
    return dict(report, state="gap",
                goal="Различать направление переноса в поиске решений.",
                inputs="Один проект, объект и два номера папок с сохранением ведущих нулей.",
                output="Только ссылка на запись или отсутствие совпадения.",
                acceptance=" ".join(criteria[key] for key in sorted(failures)),
                rollback="Оставить действующий поиск без подключения фильтра.")
