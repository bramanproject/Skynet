"""Owner-private, local preparation only. No tool execution from listing text."""
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import logging

from . import market

VERSION = 2
GOAL = "Цель — зарабатывать на выполненных заказах и учитывать только подтверждённые поступления."
PITCH = {
    "CRM": ("Сверка CRM перед импортом",
            "I can flag repeated addresses and invalid rows in a sample export without changing your CRM. Which fields identify a deal?"),
    "Таблицы": ("Сверка сумм в таблице",
                "I can compare quantities, unit prices and line totals on a small sample. What columns and rounding rules do you use?"),
    "API": ("Проверка повторной доставки событий",
            "I can test duplicate and malformed events locally. Could you share a sample payload with dummy values and the expected response?"),
    "Telegram-бот": ("Приём заявок в Telegram",
                     "I can prototype a request form using dummy data. What should the bot collect and what counts as a completed request?"),
}


def sample(topic):
    """Run a bounded service sample and independently verify expected findings."""
    if topic == "CRM":
        from pilots.crm_audit import audit
        report = audit(b"email;amount\na@example.test;400\nA@example.test;50\nwrong;300\nb@example.test;200")
        if report.splitlines()[1:] != ["1;email_repeated","2;email_repeated","3;email_format","4;ok"]:
            raise ValueError("CRM sample failed")
        return "Из 4 записей адрес повторяется в строках 1 и 2, в строке 3 неверный формат. Строка 4 без замечаний."
    if topic == "Таблицы":
        from .invoice_worker import review, HEADER
        data = (HEADER+"\nX;шт;3;120;350\nY;шт;2;25;50").encode()
        if review(data,"400") != dict(records=2,total_status="matches",review=[dict(line=1,flags=["math"])]):
            raise ValueError("Totals sample failed")
        return "Итог 400 совпал с суммой строк. В первой строке 3 × 120 = 360, указано 350. Расхождение 10."
    if topic == "API":
        payloads = ('{"id":1,"qty":2}', '{"id":1,"qty":2}', '{"id":2,"qty":-1}', '{"id":3,"qty":5}')
        accepted = {}
        outcomes = []
        for raw in payloads:
            item = json.loads(raw)
            if item["qty"]<=0:
                outcomes.append("invalid")
            elif item["id"] in accepted:
                outcomes.append("duplicate")
            else:
                accepted[item["id"]] = item["qty"]
                outcomes.append("accepted")
        if outcomes!=["accepted","duplicate","invalid","accepted"] or sum(accepted.values())!=7:
            raise ValueError("Event sample failed")
        return "Из 4 учебных событий принято 2. Повтор пропущен, отрицательное количество отклонено. Итог 7 единиц."
    if topic == "Telegram-бот":
        from .invoice_worker import process, HELP, RU
        if process("350\n"+RU+"\nX;шт")!=HELP or "произведение" not in process("350\n"+RU+"\nX;шт;3;120;350"):
            raise ValueError("Form sample failed")
        return "Локальный обработчик бота вернул подсказку на неполную строку и нашёл ошибку в исправленной по формату заявке."
    raise ValueError("Unknown topic")


def candidates(store,settings,owner,now,available=None):
    stamp = market._stamp(now)
    states = {k:store.market_state(k) for k in market.enabled(settings)}
    merged = {"cards":{},"votes":{str(owner):{}}}
    from .opportunity_book import identity, project
    blocked={row["key"] for row in project(states,owner,now)["records"]
             if row["state"] in ("rejected","conflict")}
    sources={}
    hidden = set()
    for key,state in states.items():
        votes = state.get("votes",{}).get(str(owner),{})
        cards = state.get("cards",{})
        hidden.update(cards[k]["url"] for k,(_,label) in votes.items() if label<0 and k in cards)
        if not market.eligible(state,now) or not 0<=stamp-state.get("success",0)<(7200 if key in ("him","wwr") else 3600):
            continue
        sources.update({k:key for k in state.get("latest",[])})
        merged["votes"][str(owner)].update(votes)
        merged["cards"].update({k:cards[k] for k in state.get("latest",[]) if k in cards})
    ranked = market.shortlist(merged,owner,now)
    # First prefer individual projects, then explicitly marked contract vacancies.
    seen = set(hidden)
    selected = []
    for number,row in sorted(ranked,key=lambda pair:pair[0].startswith(("c","h","r"))):
        key=identity(sources[number],row["url"])
        if key in blocked or (key and key in seen):
            continue
        if row["url"] in seen or not row["topics"] or row["topics"][0] not in PITCH:
            continue
        if available is not None and row["topics"][0] not in available:
            continue
        if key:
            seen.add(key)
        seen.add(row["url"])
        selected.append((number,row))
        if len(selected)==3:
            break
    if len(selected) > 1:
        from .skill_lab import sales_order
        return sales_order(store.learning_snapshot(), states, owner, selected)
    return selected


def signature(number,row):
    payload = json.dumps([VERSION,number,row],sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def prepare(number,row,example):
    topic = row["topics"][0]
    english = number.startswith(("d","h","c","r"))
    letter = "Hello! "+PITCH[topic][1] if english else "Здравствуйте! "+market.QUESTIONS[topic]
    if topic == "CRM":
        letter += " — Linevia CRM"
    return dict(number=number,signature=signature(number,row),topic=topic,example=example,
                step=market.STEPS[topic],draft=letter)


def update(store,settings,now):
    if not settings.telegram_ready or not market.enabled(settings) or store.is_paused():
        return 0
    day = now.astimezone(timezone.utc).date().isoformat()
    changed = 0
    for owner in sorted(settings.telegram_allowed_user_ids):
        previous = store.sales_snapshot(owner)
        current = previous.get("version")==VERSION and previous.get("day")==day
        samples = previous["samples"].copy() if current else {}
        retries = previous.get("retries",{}).copy() if current else {}
        stamp = market._stamp(now)
        for topic in PITCH:
            if topic in samples:
                continue
            deadline, delay = retries.get(topic, (0, 0))
            if stamp < deadline:
                continue
            try:
                samples[topic] = sample(topic)
            except Exception:
                # Local checks only. Persist backoff across minute ticks and restarts.
                delay = min(3600, max(300, delay * 2))
                retries[topic] = [stamp + delay, delay]
                logging.getLogger("skynet").warning("Sales sample failed index=%d retry_seconds=%d",
                                                     list(PITCH).index(topic), delay)
            else:
                retries.pop(topic, None)
        rows = candidates(store,settings,owner,now,samples)
        old = {r["signature"]:r for r in previous.get("offers",[]) if previous.get("day")==day}
        offers = []
        for number,row in rows:
            topic = row["topics"][0]
            if topic in samples:
                offers.append(old.get(signature(number,row)) or prepare(number,row,samples[topic]))
        snapshot = dict(day=day,version=VERSION,samples=samples,offers=offers)
        if retries:
            snapshot["retries"] = retries
        if previous==snapshot:
            continue
        if store.save_sales(owner,previous,snapshot):
            changed += 1
            logging.getLogger("skynet").info("Sales cycle samples=%d offers=%d",len(samples),len(offers))
    return changed


def _offer_check(store, number, topic, row):
    if topic not in ("CRM", "Таблицы") or not row.get("probe") or store.is_paused():
        return ""
    try:
        from .self_build import active_program
        from .offer_rules import criterion
        program = active_program(store, topic)
        if program is not None:
            return criterion(topic, program, row["probe"], number.startswith(("d","h","c","r")))
    except ImportError:
        return ""
    except Exception:
        # An optional, unavailable rule must not hide the original draft.
        logging.getLogger("skynet").warning("Offer criterion unavailable")
    return ""


def panel(store,settings,owner,arg="",now=None):
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError("Owner required")
    now = now or datetime.now(timezone.utc)
    args=arg.casefold().split()
    if args and args[0]=="calc":
        from .order_quote import panel as quote
        return quote(store,settings,owner,now,args[1:])
    if args and args[0]=="crm":
        from .opportunity_book import panel as crm_panel
        if len(args)>2 or len(args)==2 and not (args[1].isdecimal() and len(args[1])<=3):
            return "Выбери страницу командой /sales crm 1."
        return crm_panel(store,settings,owner,now,int(args[1]) if len(args)>1 else 1)
    state = store.sales_snapshot(owner)
    cash = store.financial_summary("RUB")
    lines = [GOAL, f"Подтверждённые поступления в учёте · {Decimal(cash['confirmed_inflows_minor'])/100:.2f} ₽."]
    if store.is_paused():
        lines.append("Новые задачи на паузе.")
    if state.get("version")!=VERSION or state.get("day")!=now.astimezone(timezone.utc).date().isoformat():
        return "\n".join(lines+["За сегодня подготовки пока нет."])
    if state.get("retries"):
        missing = [topic for topic in PITCH if topic in state["retries"]]
        lines.append("Проверка примера не прошла · " + ", ".join(missing) +
                     ". После успешной перепроверки подготовка возобновится автоматически.")
    live = {signature(n,r):r for n,r in candidates(store,settings,owner,now,state["samples"])}
    offers = [r for r in state["offers"] if r["signature"] in live]
    if arg.strip().casefold()=="demo":
        lines.append("Примеры на вымышленных данных")
        lines.extend(PITCH[k][0]+" · "+v for k,v in state["samples"].items())
        if "CRM" in state["samples"]:
            lines.append("Черновик услуги для отдела продаж\nПеред загрузкой списка в CRM проверю выгрузку "
                         "до 500 строк с адресами и суммами. Верну номера повторов, пустых полей и ошибок "
                         "формата. Доступ к CRM не нужен. Повторы не объединяю. Для начала хватит "
                         "десяти обезличенных строк с сохранёнными повторами.")
    elif not offers:
        lines.append("Актуальных предложений пока нет. Причины — /screening.")
        lines.append(f"Проверено примеров услуг · {len(state['samples'])} из {len(PITCH)}. Показать — /sales demo.")
    else:
        lines.append(f"Подготовлено · {len(offers)}. Учебные примеры — /sales demo.")
        choice = arg.strip().casefold() or offers[0]["number"]
        for offer in offers:
            n = offer["number"]
            row = live[offer["signature"]]
            kind = "Контрактная вакансия" if n.startswith(("c","h","r")) else "Проект"
            lines.append(f"{kind} · {offer['topic']} · /sales {n}")
            if n==choice:
                from .work_probe import key, progress
                check = store.probe_status(owner,key(owner,offer["signature"]))
                if check:
                    status = progress(store,owner,offer["signature"])
                    lines.append(f"Учебная проверка · {status} · /result {check['id']}")
                if getattr(settings,"director_trial",False):
                    review = store.desk_result(owner,offer["signature"])
                    if review and review["status"]=="done" and review["result"]:
                        from .desk_loop import REJECTED
                        lines.append(review["result"].removeprefix(REJECTED))
                        if review["result"].startswith(REJECTED):
                            continue
                if n.startswith("r"):
                    lines.append("Источник · We Work Remotely")
                lines += [row["url"], "Первый этап · "+offer["step"],
                          "Учебный пример · "+offer["example"], "Черновик · "+offer["draft"]]
                criterion = _offer_check(store, n, offer["topic"], row)
                if criterion:
                    lines.append(criterion)
        lines.append("До отклика сверить ТЗ, статус, цену отклика и условия работы с командой.")
    lines.append("Отправок и оплат через этот модуль нет.")
    return "\n\n".join(lines)
