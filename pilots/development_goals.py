"""Select development objectives from the verified local Stage 2 snapshot.

These records are inputs to a controller. They do not grant permission to act.
An accepted objective key is consumed by the controller, never by updating the
owner agenda. A new commit alone must not reissue an accepted objective.
"""
from hashlib import sha256
import json

from skynet_runtime import audit, audit_resume, owner_plan


# Only a specifically recorded outstanding experiment may extend a bench result.
# Retire it when the evidence moves on. Never emit free-form checkpoint text.
_FOLLOW_UP = {
    53: ("Автоматизировать извлечение фактов из второго источника.",
         "Извлечь факт из второго проверенного источника без исполнения содержимого страницы."),
    49: ("Проверить отмену для пакета зависимых правил.",
         "Отменить пакет из двух зависимых правил и проверить обе версии после перезапуска."),
    47: ("На новой задаче измерить пропуски и ложные предложения.",
         "Для другого класса ошибок заранее зафиксировать эталон и посчитать пропуски и ложные правки."),
    46: ("Перенести генерацию критериев на второй класс задач.",
         "Получить проверки для остановки и возобновления задания, включая повтор уже принятого ответа."),
    43: ("Проверить динамические импорты отдельно.",
         "Сопоставить подсказки динамических импортов с затронутыми тестами без исполнения исходников."),
}
_MILESTONES = {
    48: "Проверить самостоятельную передачу рецензенту без оператора, отказ и восстановление без повторной отправки.",
    50: "Дать новую задачу вне арифметики с независимой оценкой без ручной передачи.",
    51: "Найти навык для второй профессии, проверить независимые примеры и отказ после отзыва.",
    53: "Проверить пример из официальной документации в изолированной среде.",
    52: "Сохранить только типы шагов и проверки результата, затем применить маршрут к другому проекту.",
    55: "Пройти урок на новых данных в изоляции и проверить очистку.",
    54: "Выбрать упражнение по повторяющимся причинам отказа и прекратить тренировку после успеха.",
    57: "Учесть тайм-ауты, пропуски и вмешательства оператора, сравнить два способа на одной выборке.",
    63: "На локальном каталоге отсеять дубли и источники с неподтверждёнными условиями доступа.",
    92: "Проверить передачу результата между ролями, обнаружение ошибки и отказ от самопроверки.",
    93: "Восстановить очередь после сбоя исполнителя и сверить резерв на локальном стенде.",
}
_ORDER = (48, 49, 50, 51, 54, 55, 53, 92, 52, 46, 47, 43, 57, 93, 63)


def _validate_graph(steps):
    done, path = set(), set()

    def visit(n):
        if type(n) is not int or n not in steps or n in path:
            raise ValueError("Invalid audit dependency")
        if n not in done:
            path.add(n)
            for parent in audit.NEEDS.get(n, ()):
                visit(parent)
            path.remove(n)
            done.add(n)

    for n in audit.NEEDS:
        visit(n)


def goals():
    """Return at most twelve bounded, non-private objectives in dependency order."""
    state, _, changed = audit_resume.read(audit.PLAN)
    isolated = {path for row in state.values() if row["state"] == "stale" for path in row["files"]}
    if set(changed) - isolated:
        raise ValueError("Recheck changed audit evidence")
    checks = audit.stage_checks()
    _validate_graph(checks)
    agenda = owner_plan.checked(json.loads(
        (audit_resume.ROOT / "skynet_runtime/owner_agenda.json").read_text(encoding="utf-8")))
    completed = audit.consistent({n: r["scope"] for n, r in state.items() if r["state"] == "bench"})
    available = {row["number"] for row in audit.queue_view(agenda, {}, {}, completed)
                 if "number" in row and row["state"] in ("ready", "done")}
    result = []
    for n in _ORDER:
        if n not in available:
            continue
        row = state[n]
        outstanding = row.get("next", "")
        if n in _FOLLOW_UP:
            prefix, milestone = _FOLLOW_UP[n]
            if n not in completed or not outstanding.startswith(prefix):
                continue
        else:
            if row["state"] not in ("partial", "open"):
                continue
            milestone = _MILESTONES[n]
        goal = audit.STEPS[n]
        check = milestone + " " + checks[n]
        identity = [audit.PLAN["source"]["sha256"], audit.PLAN["version"], n,
                    goal, check, outstanding]
        key = sha256(json.dumps(identity, separators=(",", ":")).encode()).hexdigest()
        result.append(dict(step=n, goal=goal[:200], check=check[:480], key=key))
    return result
