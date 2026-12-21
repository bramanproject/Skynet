"""Read reviewed owner priorities from this build. Never dispatch comments or tools."""
import json
from pathlib import Path

FILE = Path(__file__).with_name("owner_agenda.json")
LEVELS = ("system", "plan", "long", "goal")
GROUPS = {
    "dialogue-routing": "core", "dialogue-output": "core", "director-control": "core",
    "crm-csv": "desk", "queue-recovery": "desk", "invoice-queue": "desk",
    "invoice-check": "desk", "order-screen": "sales", "order-margin": "sales",
}
LABELS = {"system": "сейчас", "plan": "следующий этап",
          "long": "долгосрочно", "goal": "конечная цель"}
SECTIONS = dict(owner="Владелец", git="GitHub", rail="Railway", tg="Telegram", core="Директор",
                ai="DeepSeek", learn="Самопроверка", sales="Заказы", desk="Мастерская",
                mentor="Старший брат", engineer="Саморазвитие", staff="ИИ-сотрудники",
                browser="Браузер", model="Своя модель", voice="Голос", media="Медиастудия",
                business="Новые бизнесы", independence="Самостоятельность",
                research="Исследования", capital="Реинвестирование", memory="Память",
                scale="Масштабирование", human="Команда людей", products="Продукты",
                brief="Подготовка заданий", lipsync="Липсинк",
                lab="Лаборатория", finance="Финансы", payments="Платёжные системы")


def preferences():
    try:
        from .owner_plan import current
        data = current()["priorities"]
        if type(data) is dict:
            return {key: value for key, value in data.items() if key in SECTIONS and value in LEVELS}
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return {}


def rank(skill, choices):
    # An unset group has ordinary priority. A postponed skill is still checked.
    return LEVELS.index(choices.get(GROUPS.get(skill), "system"))


def heading():
    choices = preferences()
    if not choices:
        return ""
    order = sorted(choices, key=lambda k: LEVELS.index(choices[k]))
    return "Приоритеты владельца · " + ", ".join(
        SECTIONS[k] + " — " + LABELS[choices[k]] for k in order)


def saved_with_current(store, current):
    """Read-only comparison. Keep the daily snapshot unchanged and label stale lines."""
    if not current:
        return "План ещё не сохранён."
    from .learning import priority
    latest = priority(store)
    report = current["report"]
    previous = next((line for line in report.splitlines() if line.startswith("Развитие · ")), "")
    current_heading = heading()
    old_heading = next((s for s in report.splitlines() if s.startswith("Приоритеты владельца · ")), "")
    from .owner_plan import next_line
    task = next_line()
    old_task = next((s for s in report.splitlines() if s.startswith("План владельца · ")), "")
    if latest != previous or current_heading != old_heading or task != old_task:
        return ("Текущая рекомендация\n" + (current_heading + "\n" if current_heading else "") +
                ((task or "Нет активных поручений.") + "\n" if task or old_task else "") +
                (latest or "Нет свежих проверок.") +
                "\n\nИстория · " + current["day"] + " UTC · рекомендация изменилась\n" + report)
    return current["day"] + " UTC\n" + report
