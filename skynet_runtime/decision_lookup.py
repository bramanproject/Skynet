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


# Only matching subjects with an explicit, reviewed polarity form a conflict.
_ACTIONS = {"включить": ("switch", True), "не включать": ("switch", False),
            "отключить": ("switch", False),
            "выключить": ("switch", False), "разрешить": ("allow", True),
            "запретить": ("allow", False)}
for _verb in ("публиковать", "отправлять", "использовать", "удалять", "запускать", "проверять"):
    _ACTIONS[_verb] = (_verb, True)
    _ACTIONS["не " + _verb] = (_verb, False)


def warnings(rows, today, only=None):
    """Report source IDs only. Explicit ISO end dates are inclusive, in UTC."""
    groups = {}
    alerts = []
    for row in rows:
        if row.get("kind") != "решение" or not _reference(row):
            continue
        number = row["id"]
        text = " ".join(row["text"].casefold().replace("ё", "е").split()).rstrip(".")
        end = re.search(r" до ([0-9]{4}-[0-9]{2}-[0-9]{2})$", text)
        if end:
            try:
                expired = datetime.strptime(end[1], "%Y-%m-%d").date().isoformat() < today
            except ValueError:
                alerts.append(("Проверь дату", [number]))
                continue
            if expired:
                alerts.append(("Истёк срок", [number]))
                continue
            text = text[:end.start()]
        for verb, (action, positive) in _ACTIONS.items():
            if text.startswith(verb+" "):
                subject = text[len(verb)+1:]
                # Preserve qualifiers and order. The search token set is too broad here.
                if action == "проверять":
                    subject = re.sub(r"^(?:резервную копию|бекап)(?= |$)", "бэкап", subject)
                groups.setdefault((action, subject), {True: [], False: []})[positive].append(number)
                break
    for sides in groups.values():
        if sides[True] and sides[False]:
            alerts.append(("Противоречие", sides[True]+sides[False]))
    return [label+" · Telegram · "+", ".join("№"+str(i) for i in ids)+
            ". Уточни решение. Права без изменений."
            for label, ids in alerts if only is None or only in ids]
