"""Audit 54–56. Build a local CRM course from observed failures, without activation."""
from itertools import combinations

from skynet_runtime.skill_cycle import score


def _validate(profile):
    if type(profile) is not int or not 0 <= profile <= 7:
        raise ValueError("Unknown CSV profile")


def _probes():
    # Keep data constant while varying the three independent import conditions.
    axes = ("delimiter", "headers", "order")
    expected = "record;checks\n1;email_repeated\n2;amount_invalid|email_repeated\n"
    for size in range(len(axes) + 1):
        for topic in combinations(axes, size):
            sep = "," if "delimiter" in topic else ";"
            head = ("Почта", "Сумма") if "headers" in topic else ("email", "amount")
            rows = (head, ("art@example.test", "12"), ("ART@example.test", "0"))
            raw = "\n".join(sep.join(row[::-1] if "order" in topic else row) for row in rows)
            yield topic, (raw.encode(), expected)


_GOALS = {
    "basic": "Сверить флаги всех строк, включая первое вхождение дубля.",
    "delimiter": "Прочитать разделитель из заголовка и сохранить границы полей.",
    "headers": "Сопоставить русские названия с email и amount.",
    "order": "Определить порядок полей по заголовку.",
}


def course(profile):
    """Return minimal failing conditions with worked examples and affected counts."""
    _validate(profile)
    topics, tasks = zip(*_probes())
    solved = score(profile, tasks)
    failed = [topic for i, topic in enumerate(topics) if i not in solved]
    lessons = []
    for topic, (raw, expected) in zip(topics, tasks):
        if topic not in failed or any(set(other) < set(topic) for other in failed):
            continue
        focus = topic or ("basic",)
        lessons.append({
            "focus": focus,
            "goal": " ".join(_GOALS[key] for key in focus),
            "affected": sum(set(topic) <= set(other) for other in failed),
            "csv": raw.decode(),
            "expected": expected,
        })
    return sorted(lessons, key=lambda item: -item["affected"])


# Separate, manually labelled fixtures. No probe rows, example solutions or
# normalizer output are used to construct the exam.
_EXAM = (
    ("basic", "email;amount\n;7\nbad;", "1;email_missing\n2;email_format|amount_missing"),
    ("delimiter", "email\tamount\nx@example.test\t0,01", "1;ok"),
    ("headers", "Электронная почта;Сумма сделки\nbad;0", "1;email_format|amount_invalid"),
    ("order", "amount;email\n;ok@example.test", "1;amount_missing"),
    ("mixed", "Сумма сделки\tE-mail\n5\tb@example.test\n0\tB@example.test\n3\t;",
     "1;email_repeated\n2;amount_invalid|email_repeated\n3;email_format"),
    ("quoted", 'amount,email\r\n"25,10",a@example.test\r\n', "1;ok"),
    ("duplicate_header", "Почта;E-mail\nx@example.test;y@example.test", None),
    ("extra_cell", "email;amount\nok@example.test;5;6", None),
)


def exam(profile):
    """Expose failed topics only. Report a pass on the whole fixed exam only."""
    _validate(profile)
    tasks = [(raw.encode(), None if key is None else "record;checks\n" + key + "\n")
             for _, raw, key in _EXAM]
    solved = score(profile, tasks)
    failures = [name for i, (name, _, _) in enumerate(_EXAM) if i not in solved]
    return {"passed": len(solved), "total": len(tasks), "failed": failures}
