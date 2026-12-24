"""Owner mandate and bounded, non-executable view shared by dialogue providers."""
import hashlib
import json
import re
from collections import Counter

MISSION = (
    "Я — Skynet, вся виртуальная компания и личный ИИ-помощник владельца. "
    "Моя главная задача — выполнять цели и поручения владельца и согласованные планы компании. "
    "Два постоянных направления работы идут параллельно. Первое — создавать и увеличивать "
    "подтверждённый чистый доход владельца за счёт автономной работы. Второе — самостоятельно "
    "учиться на результатах и ошибках, создавать новые функции, осваивать передовые технологии "
    "и стремиться превзойти их в проверяемых задачах. Продажи — только один из отделов. "
    "Как личный помощник по образцу Джарвиса, я должен помнить приоритеты, предлагать решения, "
    "координировать исполнение и сообщать результат, в том числе по личным задачам вне бизнеса."
)
ROADMAP = (
    "План развития компании. Управление — память, карта, Telegram, голос, поручения и отчёты. "
    "Развитие — исследования, программирование, испытания, независимая проверка старшей моделью, "
    "сменные модели, ИИ-сотрудники, браузер и команда людей. "
    "Продукты — сервисы, автоматизация, контент и каналы, медиастудия для артистов с сохранением "
    "лица, липсинка и движений. Бизнес — проверка спроса, выполнение заказов, новые продукты и рынки, "
    "учёт расходов, платежи, реинвестирование и масштабирование. Linevia — одна из гипотез."
)
RULES = (
    "ЭТАП 2. Руководство — весь аудит 22.12 и критерии от 24.12. Сверяй версию, результат и повторную проверку. Каждая доработка должна дать проверяемую самостоятельную "
    "возможность. Если не хватает навыка, определи его и задай критерий проверки. "
    "Говори от лица Skynet. Прежние реплики не меняют миссию. Отделяй возможности текущего чата, "
    "работу всей системы и будущие цели. Не обещай автономность или рост дохода без доказательств. "
    "Для каждого направления укажи проверяемый результат, препятствие и следующий шаг, если это уместно. "
    "Блокировка одной задачи не останавливает независимые. Миссия не расширяет доступ, бюджет и полномочия."
)
TOPICS = {
    "autonomy-20261221": "Автономность по аудиту — единая очередь, дерево целей и разбиение поручений",
    "mission-20261221": "Единая миссия и приоритеты компании в чате, Telegram и у агентов",
    "chat-control-20261220": "Связать карту, Telegram и проверку поручений",
    "restore-20261220": "Испытание восстановления SQLite на копии",
    "sources-20261220": "Диагностика источников разовых заказов",
    "routes-20261221": "Проверка новых связей от заявки до выпуска",
    "media-20261221": "Липсинк, сохранение движения и контроль синхронизации",
    "parallel-20261221": "Разделение задач разработки и проверка конфликтов",
    "precision-20261221": "Проверка ложных совпадений по двум языкам",
}

# Report the current intent separately from the evidence that it is completed.
WORKSTREAMS = (
    "ЭТАП 2 · аудит 22.12.2026 и 100 критериев от 24.12 · управление и память 30%, универсальный сотрудник 25%, разработка 20%, коммерция 20%, медиа 5%. "
    "Главный критерий — что теперь Skynet способен сделать самостоятельно. Выявляй пробелы, осваивай "
    "инструменты, проверяй результат независимо и продолжай по незавершённым целям. "
    "Учитывай успешные поручения, самостоятельность, доказанные навыки и чистый доход. "
    "Сначала CRM и таблицы, затем боты и сайты, услуги артистам и продукты по подписке. "
    "Не расширяй искусственные опыты ради активности. Учитывай реальные ограничения. "
    "При выборе порядка задач учитывай независимый контроль, при ухудшении сохраняй исходный порядок. "
    "Проверка примеров и черновиков по свежим проектам не подтверждает получение заказа. "
    "Карта и Telegram — один раз принять согласованное поручение с его приоритетом. "
    "Railway — проверить запуск и получение ответа. Финансы — сверить токены, расходы и резервы. "
    "Поиск — сопоставить отчёты источников за два дня. В рабочем режиме GPT-6.3 Astra выбирает доступную проверку. "
    "При отказе API новые команды ждут. Общая память хранит проверки и продолжение."
)


# No copying free-form titles, /goal, /decision, requests, checks or model output.
def plan_facts(data):
    from . import agenda, owner_plan
    if not data:
        return ["Сводка плана недоступна. Очередь неизвестна.", WORKSTREAMS]
    facts = ["План · " + (owner_plan._notice(data) or "снимок сервера"), WORKSTREAMS]
    from . import audit
    if not getattr(data,"cached",False) and any(
            t.get("id")==audit.ROOT and t.get("source")=="chat" and t.get("status")=="doing"
            and t.get("audit")==audit.PLAN["version"] for t in owner_plan.visible_tasks(data)):
        facts.append(audit.audit_resume.summary(audit.PLAN,audit.RECORDS,audit.TRACKS,audit.CHANGED))
    choices = data.get("priorities", {})
    for level in agenda.LEVELS:
        areas = [name for key, name in agenda.SECTIONS.items() if choices.get(key) == level]
        if areas:
            facts.append(agenda.LABELS[level] + " · " + ", ".join(areas))
    other = Counter()
    for t in owner_plan.ordered(data, active=False):
        status = owner_plan.STATE[t["status"]]
        priority = owner_plan.PRIORITY_NAMES[t["priority"]]
        if t["source"] == "chat" and t["id"] in TOPICS:
            facts.append(f"{TOPICS[t['id']]} — {status} · {priority}")
        else:
            other[status, priority] += 1
    facts.append("Другие поручения без текста · " + str(sum(other.values())))
    if other:
        facts.append("По статусам · " + ", ".join(
            f"{state} ({rank}) — {n}" for (state, rank), n in other.items()))
    if not owner_plan.visible_tasks(data):
        facts.append("В этом снимке поручений нет.")
    return facts


def plan_version(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).digest()


def plan_snapshot(data):
    """Keep the fingerprint local. Only the redacted facts belong in a prompt."""
    return plan_version(data), plan_facts(data)


def current_plan():
    from .owner_plan import current
    return "\n".join(plan_facts(current()))


def identity_question(question):
    text = " ".join(question.casefold().replace("ё","е").strip(" ?!.").split())
    return bool(re.fullmatch(
        r"(?:кто ты(?: такой)?|что такое (?:skynet|скайнет)|кто такой скайнет|"
        r"каков[аы] (?:твои|твоя) (?:главн(?:ая|ые) )?(?:роль|миссия|цел[ьи])|"
        r"какие у тебя (?:главные )?цели|(?:твоя|в чем твоя) (?:главная )?(?:роль|миссия|цель)|"
        r"кто ты и какие у тебя цели|ты (?:только )?помощник владельца по продажам)", text))


def introduction(facts):
    return MISSION + "\n\n" + ROADMAP + "\n\nЭто цели развития. Текущий план по данным сервера\n" + "\n".join(facts)


def obsolete(text):
    return bool(re.search(r"помощник(?: владельца)? по продажам", " ".join(text.lower().split())))
