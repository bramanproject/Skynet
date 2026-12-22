"""Local lookup of decision references in already scoped, decoded snapshots.

This is a small Russian vocabulary, not a general language model. Results
locate notes for inspection. They never authorize actions or resolve conflicts.
"""
from datetime import datetime, timezone
import re


# Expand only reviewed equivalents. Preserve unknown terms and numbers as
# constraints instead of letting a common topic override a specific request.
_GROUPS = (
    "релиз релиза релизом выпуск выпуска выпуском",
    "бэкап бэкапа бекап бекапа",
    "проверка проверку проверить проверять сверка сверить",
    "импорт импорта импорте загрузка загрузки загрузке",
    "таблица таблицы таблицу",
    "повтор повторы дубли дубликаты",
    "почта почты email",
    "сумма суммы сумму",
)
_TERMS = {word: group.split()[0] for group in _GROUPS for word in group.split()}
_SKIP = {"как", "что", "по", "о", "об", "с", "в", "при", "на", "и",
         "решили", "решение", "найди", "покажи", "было"}


def _terms(text):
    text = re.sub(r"\bрезервн(?:ая копия|ую копию|ой копии)\b", "бэкап",
                  " ".join(text.casefold().replace("ё", "е").split()))
    return {_TERMS.get(word, word) for word in re.findall(r"\w+", text) if word not in _SKIP}


def _reference(row):
    if (type(row.get("id")) is not int or not 0 < row["id"] < 10**18
            or row.get("source") != "owner-telegram" or type(row.get("created")) is not str):
        return None
    try:
        date = datetime.fromisoformat(row["created"])
        if date.tzinfo is None or date.isoformat() != row["created"]:
            return None
        stamp = date.astimezone(timezone.utc).isoformat()
    except (ValueError, OverflowError):
        return None
    return dict(id=row["id"], source="owner-telegram", created=stamp)


def locate(snapshots, owner, project, query):
    """Return one source pointer or None. Never scan outside the exact project."""
    if (type(owner) is not int or owner <= 0 or type(project) is not str
            or not re.fullmatch(r"[a-zа-яё]{1,32}", project)
            or type(query) is not str or len(query) > 200):
        return None
    terms = _terms(query)
    if len(terms - {"перед", "после", "не", "без", "до"}) < 2:
        return None
    rows = snapshots.get(f"project-memory:v1:{owner}:{project}")
    if not isinstance(rows, list) or len(rows) > 10:
        return None
    matches = []
    for row in rows:
        if not isinstance(row, dict) or row.get("kind") != "решение":
            continue
        text = row.get("text")
        if type(text) is str and len(text) <= 200 and terms <= _terms(text):
            matches.append(row)
    if len(matches) != 1:
        return None
    match = matches[0]
    if sum(isinstance(r, dict) and r.get("id") == match.get("id") for r in rows) != 1:
        return None
    return _reference(match)
