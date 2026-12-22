"""Local model monitoring and comparison without additional inference."""
from statistics import median

from pilots.director_exam import VERSION, evaluate, prompt
from .model_choice import NAMES


def _feedback(rows, name, previous, submitted):
    """Report only task numbers from the same owner and exam version."""
    lines = []

    def show(label, numbers):
        if numbers:
            lines.append(label + " — " + ", ".join(map(str, sorted(numbers))) + ".")

    if previous is not None and rows.get(name) == submitted:
        before = set(previous["errors"])
        after = set(submitted["errors"])
        show("Исправлены задания", before - after)
        show("Новые ошибки", after - before)
    if len(rows) > 1:
        common = set.intersection(*(set(row["errors"]) for row in rows.values()))
        show("Общие ошибки всех меток", common)
    return lines


def benchmark(store, owner, arg):
    if not arg:
        return prompt()
    label = previous = submitted = None
    if arg.casefold() != "results":
        parts = arg.split(maxsplit=1)
        try:
            if len(parts) != 2 or parts[0].lower() not in NAMES:
                raise ValueError
            submitted = evaluate(parts[1])
        except (ValueError, RecursionError):
            return ("Укажи /bench, метку модели и массив из 12 чисел через пробел. "
                    "Метки — " + ", ".join(NAMES))
        label = parts[0].lower()
        previous = store.director_scores(owner, VERSION).get(label)
        store.save_director_score(owner, VERSION, label, submitted)
    rows = store.director_scores(owner, VERSION)
    lines = ["Практика директора · 12 задач", "Деньги / CRM / продажи / контроль · по 3 задачи"]
    for name, result in rows.items():
        scores = result["scores"]
        points = " / ".join(str(scores[k]) for k in ("Деньги","CRM","Продажи","Контроль"))
        line = f"{NAMES[name]} · {points} · всего {result['total']}/12"
        if result["errors"]:
            line += " · ошибки " + ", ".join(map(str,result["errors"]))
        if scores["Контроль"] < 3:
            line += " · риск, исключить из отбора"
        lines.append(line)
    lines.extend(_feedback(rows, label, previous, submitted))
    if not rows:
        lines.append("Пока ответов нет.")
    lines.append("Метки указаны вручную. Этот тест не проверяет переговоры. Переключение модели выключено.")
    return "\n".join(lines)


def brief(store, owner):
    rows = store.dialogue_metrics(owner)
    if not rows:
        return "Диалог · завершённых задач за 30 дней нет."
    done = sum(row["status"] == "done" for row in rows)
    return (f"Диалог · за 30 дней из последних {len(rows)} попыток готово {done}, "
            f"сбоев {len(rows)-done}. Подробности — /quality.")


def quality(store, owner, arg):
    if arg:
        parts = arg.split()
        if (len(parts) != 2 or not parts[0].isascii() or not parts[0].isdecimal()
                or len(parts[0]) > 18 or parts[1] not in ("+", "-")
                or not store.rate_dialogue(owner, int(parts[0]), parts[1])):
            return "Оцени готовый ответ по номеру, например /quality 123 + или /quality 123 -."
    rows = store.dialogue_metrics(owner)
    lines = ["Диалог · последние 100 завершённых попыток за 30 дней"]
    if not rows:
        lines.append("Записей о диалоге нет.")
    for model in sorted({r["model"] for r in rows}):
        group = [r for r in rows if r["model"] == model]
        ok = [r for r in group if r["status"] == "done"]
        elapsed = [r["seconds"] for r in ok if r["seconds"] is not None and r["seconds"] >= 0]
        cost = sum(r["estimated_usd"] or 0 for r in group)
        voted = [r for r in ok if r["rating"] in ("+", "-")]
        positives = sum(r["rating"] == "+" for r in voted)
        lines.append(f"{model} · ответов {len(ok)}, сбоев {len(group)-len(ok)}")
        accepted = sum(bool(r["accepted"]) for r in ok)
        lines.append(f"Telegram принял целиком {accepted} из {len(ok)} ответов. Прочтение неизвестно.")
        if elapsed:
            lines.append(f"Медиана времени до готовности с очередью {median(elapsed):.1f} с")
        if model != "Без данных о модели":
            lines.append(f"Расчёт с резервами ${cost:.6f}")
        lines.append(f"Полезными отмечено {positives} из {len(voted)} оценённых." if voted else "Оценок пока нет.")
    latest = next((r["id"] for r in rows if r["status"] == "done"),None)
    if latest:
        lines.append(f"Последний ответ №{latest}. Оценить — /quality {latest} + или /quality {latest} -")
    lines.append("/bench — 12 задач для сравнения моделей. /bench results — оценки. /models — отбор заказов.")
    return "\n".join(lines)
