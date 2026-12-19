"""Private, event-driven review of fresh projects. Never execute model-supplied code."""
from datetime import datetime, timezone
import json
import logging
from types import MappingProxyType

from . import market, sales, work_probe

LOG = logging.getLogger("skynet")
KIND = "desk_review"
REJECTED = "[CHECK_FAILED] "
QUESTIONS = {
    "CRM": {"identity":"По какому полю отличать дубль от повторной сделки?",
            "rollback":"Как сверить результат импорта и восстановить исходные записи?"},
    "Таблицы": {"rounding":"Округлять каждую строку или общий итог?",
                "empty":"Как отличать пустые значения от нулей?"},
    "API": {"retry":"Какой идентификатор сохраняется при повторной доставке?",
            "failure":"Какие ошибки допускают повторный запрос?"},
    "Telegram-бот": {"retry":"Как отличить повторную отправку от новой заявки?",
                     "fields":"Какие поля обязательны для принятия заявки?"},
}


def projects(store, settings, owner, now):
    if (type(owner) is not int or owner not in settings.telegram_allowed_user_ids
            or not settings.telegram_ready or store.is_paused()):
        return {}
    snapshot = store.sales_snapshot(owner)
    if (snapshot.get("version") != sales.VERSION
            or snapshot.get("day") != now.astimezone(timezone.utc).date().isoformat()):
        return {}
    drafts = {r["signature"]:r for r in snapshot["offers"]}
    result = {}
    for number,row in sales.candidates(store,settings,owner,now,snapshot["samples"]):
        if number.startswith(("c","h","r")):
            continue
        sig = sales.signature(number,row)
        if sig in drafts:
            result[sig] = (number,row,drafts[sig])
    return result


def schedule(store,settings,now):
    if not getattr(settings,"director_trial",False) or not market.enabled(settings):
        return []
    ids = []
    for owner in settings.telegram_allowed_user_ids:
        for sig in projects(store,settings,owner,now):
            ids.append(store.enqueue(KIND,{"telegram_user_id":owner,"signature":sig},
                       lane="research",priority=215,idempotency_key=f"desk:v1:{owner}:{sig}"))
    return ids


def check_example(topic,offer):
    return sales.sample(topic)==offer["example"]


def check_draft(topic,offer):
    draft = offer["draft"]
    return (bool(draft.strip()) and offer["step"]==market.STEPS[topic]
            and "skynet" not in draft.casefold() and not market.SECRET.search(draft)
            and not market.CONTACT.search(draft))


# Only audited local functions. No arbitrary arguments, module names or URLs.
PLUGINS = MappingProxyType({"example":check_example,"draft":check_draft})


def choose(client, goal, facts, options):
    if client:
        try:
            answer = client.complete(goal+" Ответь одним ключом из options.",
                         json.dumps(dict(facts=facts,options=options),ensure_ascii=False))
            if isinstance(answer,str) and answer.strip() in options:
                return answer.strip(), True
        except (RuntimeError, ValueError, OSError, TypeError, RecursionError):
            pass
    return next(iter(options)), False


def execute(store,settings,job,clock=None):
    clock = clock or (lambda:datetime.now(timezone.utc))
    owner = job.get("owner_telegram_user_id")
    sig = job["payload"].get("signature")
    stopped = "Карточка изменилась или проверка остановлена."
    if (not getattr(settings,"director_trial",False) or not isinstance(sig,str)
            or job.get("idempotency_key")!=f"desk:v1:{owner}:{sig}"):
        return stopped

    def current():
        return projects(store,settings,owner,clock()).get(sig)

    entry = current()
    if not entry:
        return stopped
    number,row,offer = entry
    topic = row["topics"][0]
    facts = dict(topic=topic,priced=bool(row.get("rub")),title_match=bool(row.get("in_title")),
                 signals=[k for k in work_probe.PATTERNS if k in row.get("probe",[])])
    # Deterministic path for a simple card. The planner is optional, within the existing trial.
    client = work_probe.planner(store,settings,clock()) if facts["signals"] or not facts["title_match"] else None
    first,planned = choose(client,"Какую проверку выполнить первой для проекта?",facts,
                           {"example":"учебное испытание","draft":"проверка черновика"})
    checks = {}
    for name in dict.fromkeys([first,*PLUGINS]):
        if current()!=entry:
            return stopped
        try:
            checks[name] = PLUGINS[name](topic,offer)
        except (ValueError, KeyError, TypeError):
            checks[name] = False
        if not checks[name]:
            LOG.warning("Desk review failed check=%s",name)
            return REJECTED+f"/sales {number} · проверка {name} не пройдена. Нужен пересмотр."
    if current()!=entry:
        return stopped
    facts.update(first=first,checks=checks)
    options = QUESTIONS[topic]
    follow,refined = choose(client if planned else None,
                            "По итогам внутренних проверок выбери уточнение для оценки объёма работы.",
                            facts,options)
    if current()!=entry:
        return stopped
    LOG.info("Desk review verified checks=%d model_choices=%d",len(checks),planned+refined)
    return (f"/sales {number} · {topic}. Учебный пример и черновик проверены. "
            f"Решений модели {planned+refined}/2. Уточнить до оценки — {options[follow]}")


def panel(store,settings,owner,now=None):
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError
    now = now or datetime.now(timezone.utc)
    active = projects(store,settings,owner,now)
    lines = ["Рабочий цикл · проверка каждые 5 минут",
             "Поиск по свежей подборке /sales · тест примера · проверка черновика."]
    if store.is_paused() or not getattr(settings,"director_trial",False):
        return "Рабочий цикл остановлен."
    for sig,(number,_,_) in active.items():
        job = store.desk_result(owner,sig)
        status = {"queued":"в очереди","running":"в работе","failed":"ошибка","cancelled":"отменена"}
        if job and job["result"]:
            lines.append(job["result"].removeprefix(REJECTED))
        else:
            label = status.get(job["status"],"нет результата") if job else "ожидает проверки"
            lines.append(f"/sales {number} · {label}")
    if not active:
        lines.append("Нет актуальных проектов с черновиком. Запрос к модели не нужен.")
        for feed in market.enabled(settings):
            state = store.market_state(feed)
            status = state.get("status")
            if status=="ok" and not state.get("blocked"):
                counts = state.get("stats",{}).get("outcomes",{})
                losses = {k:counts[k] for k in market.REASONS if k!="match" and counts.get(k)}
                reason = market.REASONS[max(losses,key=losses.get)] if losses else "нет исключений в отчёте"
                note = "последний отбор · "+reason
            else:
                note = ("доступ остановлен" if state.get("blocked") else
                        "ошибка формата" if status=="format" else "нет подтверждённой выборки")
            lines.append(market.FEEDS[feed][0]+" · "+note)
    return "\n\n".join(lines+["Диагностика источников — /screening. Клиентам ничего не отправлено."])
