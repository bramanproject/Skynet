"""Audit 13/19. Offline reference selection and a labelled decision retrieval exam."""
import re

from skynet_runtime.decision_lookup import locate


_QUALIFIER = re.compile(r"\b(?:не|нет|ни|без|нельзя|кроме|только|запрещено|из папки|в папку)\b")


def _phrase(text):
    phrase = " ".join(text.casefold().replace("ё", "е").split()).rstrip(".?!")
    # Keep word order, negation, identifiers and qualifiers intact.
    return re.sub(r"\bрезервную копию\b", "бэкап", phrase)


def cautious_reference(snapshots, owner, project, query):
    """Filter the existing unique pointer, never choose between competing notes.

    A qualified phrase or folder route must match in full.
    This deliberately sacrifices some recall for qualified requests. It cannot infer scope in arbitrary prose.
    """
    if type(snapshots) is not dict:
        return None
    ref = locate(snapshots, owner, project, query)
    if ref is None:
        return None
    rows = snapshots[f"project-memory:v1:{owner}:{project}"]
    for row in rows:
        if type(row) is dict and row.get("id") == ref["id"]:
            phrase = _phrase(row["text"])
            question = _phrase(query)
            if _QUALIFIER.search(phrase) or _QUALIFIER.search(question):
                if phrase != question:
                    return None
            return ref
    return None


# Each witness is (query, scoped decisions in ID order, expected ID or abstain).
# Numbers are local to one question. The answer key is independent of locate().
_CASES = (
    ("проверять бэкап макета", ("Не проверять бэкап макета.",), None),
    ("импорт таблицы", ("Импорт таблицы без повторов",), None),
    ("проверять бэкап не после релиза", ("Не проверять бэкап после релиза",), None),
    ("проверить сумму", ("Проверить сумму только после сверки",), None),
    ("НЕ проверять   бэкап макета?", ("Не проверять бэкап макета.",), 1),
    ("дубли почты", ("Проверить сумму", "Повторы email при импорте"), 2),
    ("проверка бэкапа", ("Проверить резервную копию",), 1),
    ("повторы email", ("Убирать дубли почты", "Не убирать дубли почты"), None),
    ("не проверять резервную копию", ("Не проверять бэкап.",), 1),
    ("импорт таблицы 07", ("Импорт таблицы 7",), None),
)


def compare():
    """Compare errors and missed answers separately on identical synthetic inputs."""
    report = {}
    for mode, lookup in (("current", locate), ("cautious", cautious_reference)):
        errors, misses = [], []
        for number, (query, notes, expected) in enumerate(_CASES, 1):
            rows = [dict(id=i, kind="решение", text=text, source="owner-telegram",
                         created="2026-12-22T09:00:00+00:00")
                    for i, text in enumerate(notes, 1)]
            ref = lookup({"project-memory:v1:1:demo": rows}, 1, "demo", query)
            if ref is None:
                if expected is not None:
                    misses.append(number)
            elif ref["id"] != expected:
                errors.append(number)
        report[mode] = dict(total=len(_CASES), wrong=errors, missed=misses)
    return report
