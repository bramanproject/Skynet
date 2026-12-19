"""Private per-project acceptance checks. No external text in prompts or job payloads."""
from datetime import datetime, timezone
import json
import re

PATTERNS = {
    "duplicate": r"дубл|дублик|повтор|dedup|duplicat",
    "email": r"почт|e-?mail|имейл",
    "missing": r"пусты|пропуск|незаполн|missing|blank|empty",
    "amount": r"сумм|amount|стоимост|цены",
}
LABELS = {"duplicate":"повтор адреса", "email":"формат почты",
          "missing":"пустое поле", "amount":"неверная сумма"}
FLAGS = {"duplicate":"email_repeated", "email":"email_format",
         "missing":"amount_missing", "amount":"amount_invalid", "ok":"ok"}
SYSTEM = ("Построй план испытания импорта CRM на вымышленных записях. "
          "Верни только JSON-массив из 4–12 названий сценариев, по одному на строку данных. "
          "Используй только значения из required и ok. Обязательны все required и хотя бы один ok. "
          "Если есть duplicate, включи его минимум дважды. Проверь граничные позиции и повторы.")


def signals(text):
    found = [k for k, pattern in PATTERNS.items() if re.search(pattern, text)]
    # A repeated SKU is not evidence that an address check is relevant.
    return [k for k in found if not (k=="duplicate" and "email" not in found)
            and not (k=="missing" and "amount" not in found)]


def eligible(store, settings, owner, now):
    from . import sales
    if (not settings.telegram_ready or type(owner) is not int
            or owner not in settings.telegram_allowed_user_ids or store.is_paused()):
        return {}
    state = store.sales_snapshot(owner)
    if (state.get("version") != sales.VERSION
            or state.get("day") != now.astimezone(timezone.utc).date().isoformat()):
        return {}
    offered = {x["signature"] for x in state["offers"]}
    active = {}
    for number, row in sales.candidates(store, settings, owner, now, state["samples"]):
        if number.startswith(("c","h","r")) or row["topics"][0] not in ("CRM","Таблицы"):
            continue
        required = [key for key in PATTERNS if key in row.get("probe", [])]
        signature = sales.signature(number, row)
        if required and signature in offered:
            active[signature] = (number, required)
    return active


def key(owner, signature):
    return f"work-probe:v1:{owner}:{signature}"


def schedule(store, settings, now):
    ids = []
    for owner in sorted(settings.telegram_allowed_user_ids):
        for signature in eligible(store,settings,owner,now):
            existing = store.probe_status(owner,key(owner,signature))
            if existing:
                ids.append(existing["id"])
                continue
            ids.append(store.enqueue("work_probe", {"telegram_user_id":owner,"signature":signature},
                                     lane="delivery",priority=120,idempotency_key=key(owner,signature)))
    return ids


def progress(store, owner, signature):
    job = store.probe_status(owner,key(owner,signature))
    if not job:
        return None
    status = job["status"]
    if status == "done":
        result = store.get_owner_job(job["id"],owner)["result"]
        return "проверено" if result.startswith("Учебная проверка /sales ") else "пропущено"
    return {"running":"в работе","queued":"в очереди","cancelled":"отменено"}.get(status,"ошибка")


def overview(store, settings, owner, now):
    current = eligible(store,settings,owner,now)
    if not current:
        return ""
    states = [progress(store,owner,sig) for sig in current]
    return (f"Учебные проверки по актуальным проектам · подтверждено {states.count('проверено')} "
            f"из {len(states)}, ошибок {states.count('ошибка')}. Подробности — /sales.")


def plan(required, model):
    if model is not None:
        try:
            raw = model.complete(SYSTEM, json.dumps({"required":required}))
            if isinstance(raw,str) and len(raw)<=512:
                rows = json.loads(raw)
                if (isinstance(rows,list) and 4<=len(rows)<=12
                        and all(type(x) is str for x in rows)
                        and set(rows)==set(required)|{"ok"} and rows.count("duplicate")!=1):
                    return rows, "модель"
        except (RuntimeError, ValueError, RecursionError, OSError):
            pass
    return ["ok", *required, "ok", "duplicate" if "duplicate" in required else "ok"], "локально"


def verify(rows):
    from pilots.crm_audit import audit
    data = ["email;amount"]
    expected = ["record;checks"]
    for i,case in enumerate(rows,1):
        email = f"entry{i}@example.test"
        if case=="duplicate":
            email = "Same@example.test" if i==rows.index(case)+1 else "same@example.test"
        if case=="email":
            email = "bad@"
        amount = {"missing":"", "amount":"-1"}.get(case,"100")
        data.append(email+";"+amount)
        expected.append(f"{i};{FLAGS[case]}")
    if audit("\n".join(data).encode()).splitlines()!=expected:
        raise RuntimeError("Probe mismatch")


def planner(store, settings, now, category="planning"):
    # No automatic fallback to owner chat, generic model jobs or another provider.
    from dataclasses import replace
    from .model_guarded import OpenAICompatibleClient
    if (not getattr(settings,"probe_model",False) or settings.funded_model_ready
            or not settings.deepseek_key or len(settings.telegram_allowed_user_ids)!=1):
        return None
    try:
        until = datetime.fromisoformat(settings.probe_until)
    except ValueError:
        return None
    from datetime import timedelta
    if until.utcoffset() is None or now >= until or until-now > timedelta(days=30):
        return None
    # DeepSeek Flash peak cache-miss rates checked 2026-12-19. No caller-supplied URLs.
    isolated = replace(settings,openai_base_url="https://api.deepseek.com",
                       openai_api_key=settings.deepseek_key,openai_model="deepseek-flash",
                       daily_budget_usd=settings.probe_daily,monthly_budget_usd=settings.probe_monthly,
                       max_calls_per_day=settings.probe_calls,max_output_tokens=256,
                       input_usd_per_1m=0.30,output_usd_per_1m=1.20)
    if isolated.funded_model_ready:
        return OpenAICompatibleClient(isolated,store,trial=(settings.probe_until,category))
    return None


def execute(store,settings,job,clock=None):
    clock = clock or (lambda:datetime.now(timezone.utc))
    owner = job["owner_telegram_user_id"]
    signature = job["payload"].get("signature")
    current = eligible(store,settings,owner,clock()).get(signature)
    if not current:
        return "Проверка пропущена. Изменились условия или карточка."
    number, required = current
    rows, source = plan(required,planner(store,settings,clock()))
    if current != eligible(store,settings,owner,clock()).get(signature):
        return "Проверка остановлена. Изменились условия или карточка."
    verify(rows)
    details = " · ".join(LABELS[k]+" — "+", ".join(str(i) for i,x in enumerate(rows,1) if x==k)
                         for k in required)
    return (f"Учебная проверка /sales {number} · план — {source}. "
            f"Все {len(rows)} строк совпали с ожиданиями. Номера строк · {details}. "
            "Данные клиента не проверялись.")
