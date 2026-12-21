"""Read-only reviewer. No repository, tools, user messages or network targets from a model."""
import hashlib
import http.client
import json
import math
import os
import re
import threading
import logging
from contextlib import closing
from . import owner_cycle, director_core

LOG=logging.getLogger("skynet")
MODEL="gpt-6.3-astra"
PRICES={MODEL:(10,40),"gpt-6.2-sol":(2.5,10),"gpt-5.5":(5,30),"gpt-5.4":(2.5,15)}
LABELS={MODEL:"GPT-6.3 Astra","gpt-6.2-sol":"GPT-6.2 Sol","gpt-5.5":"GPT-5.5","gpt-5.4":"GPT-5.4"}
MODEL_ROUTING={"review":"Проверь патч тестов. Назови пропуски и риски перед выпуском.",
               "loop":"Диагностика повторяется. Предложи другой подход, проверку и критерий остановки.",
               "scheduler":"Найди риск в алгоритме очереди и предложи конкретную проверку восстановления. Не выдавай команд."}
SPEC=("Параллельная очередь. Готовая работа начинается сразу после завершения зависимостей. "
      "У каждого этапа своя запись по версии программы и цели. Независимые задачи продолжаются "
      "при ошибке. На паузе результаты откладываются. После перезапуска чистые вычисления можно повторить, "
      "неопределённые сетевые записи сверяются отдельно. Результат внешнего ревью не является разрешением.")
_LOCK=threading.Lock()
USED=""
LAST=""
_ERRORS={"insufficient_quota":"quota","credit_balance_exhausted":"quota","rate_limit_exceeded":"rate",
         "organization_spend_limit_exceeded":"quota","project_spend_limit_exceeded":"quota",
         "api_key_spend_limit_exceeded":"quota","model_not_found":"model","invalid_api_key":"auth",
         "unsupported_country_region_territory":"auth","unsupported_parameter":"parameters",
         "unsupported_value":"parameters"}


def audit_key():
    return (os.getenv("SKYNET_AUDIT_KEY") or os.getenv("KYNET_AUDIT_KEY","")).strip()


def configured():
    return os.getenv("SKYNET_AUDIT_MODEL","")


def limits():
    try:
        daily,monthly=(float(os.getenv("SKYNET_AUDIT_"+n+"_USD","0")) for n in ("DAILY","MONTHLY"))
    except ValueError:
        return None
    if configured() in PRICES and audit_key() and all(math.isfinite(n) and n>0 for n in (daily,monthly)):
        return daily,monthly


def evidence_for(kind,evidence):
    if kind=="review":
        from .director_pr import PATCH
        if evidence==PATCH:
            return PATCH
    if kind=="scheduler" and evidence==SPEC:
        return SPEC
    if (kind=="loop" and isinstance(evidence,dict) and set(evidence)=={"reader","coverage","lab","precision"}
            and all(type(v) is int and 0<=v<=1000000 for v in evidence.values()) and any(evidence.values())):
        return json.dumps(evidence,sort_keys=True)
    raise ValueError("Unsupported review")


def _decode(data):
    if "choices" in data:
        choice,=data["choices"]
        if choice.get("finish_reason")!="stop":
            return "truncated",""
        answer=choice["message"]["content"]
    else:
        if data.get("status")!="completed":
            return ("truncated" if data.get("status")=="incomplete" else "invalid"),""
        answer="\n".join(c["text"] for o in data["output"] if o.get("type")=="message"
                         for c in o["content"] if c.get("type")=="output_text")
    if not isinstance(answer,str) or not 0<len(answer.strip())<=2400:
        return "invalid",""
    if (director_core.SECRET.search(answer) or director_core.CONTACT.search(answer)
            or director_core.protocol_leak(answer) or re.search(r"https?://|github_pat_|gh[pousr]_|bearer\s",answer,re.I)):
        return "filtered",""
    return "queued",answer.strip()


def _send(store,model,kind,evidence,key,digest,guard):
    global USED,LAST
    budget=limits()
    if not budget or not guard():
        return "off"
    prompt=MODEL_ROUTING[kind]+" По-русски, максимум 450 знаков. Только совет, без кода и ссылок."
    cap=1800 if model!="gpt-5.4" else 1600
    body=dict(model=model,store=False,max_output_tokens=cap,reasoning=dict(effort="low"),
              instructions=prompt,input=evidence)
    payload=json.dumps(body,ensure_ascii=False).encode()
    ip,op=PRICES[model]
    ceiling=((len(payload)+1024)*ip+cap*op)/1e6
    reservation=store.reserve_usage(ceiling,100,*budget)
    if reservation is None:
        return "budget"
    sent=False
    usage=None
    try:
        if not guard():
            return "deferred"
        with store._db_lock,store.db:
            if store.is_paused() or not store.db.execute(
                "INSERT OR IGNORE INTO settings VALUES(?,?)",(key,"uncertain")).rowcount:
                return "deferred"
        with closing(http.client.HTTPSConnection("api.openai.com",timeout=90)) as conn:
            sent=True
            conn.request("POST","/v1/responses",payload,{"Content-Type":"application/json",
                         "Authorization":"Bearer "+audit_key()})
            resp=conn.getresponse()
            raw=resp.read(262145)
            if resp.status!=200:
                try:
                    error=json.loads(raw)["error"]["code"]
                except (ValueError,TypeError,KeyError):
                    error=None
                code=_ERRORS.get(error) if isinstance(error,str) else None
                code=code or {400:"parameters",401:"auth",403:"auth",404:"model",429:"rate"}.get(resp.status,"provider")
                LOG.warning("SeniorAPI v2 requested=%s http=%d reason=%s",model,resp.status,code)
                if resp.status in (400,401,403,404,429):
                    sent=False
                    with store._db_lock,store.db:
                        store.db.execute("DELETE FROM settings WHERE key=? AND value='uncertain'",(key,))
                    return code
                return "uncertain"
            data=json.loads(raw)
        actual=data.get("model",model)
        if not isinstance(actual,str) or not (actual==model or re.fullmatch(re.escape(model)+r"-\d{4}-\d\d-\d\d",actual)):
            return "mismatch"
        counts=data.get("usage") or {}
        a,b=counts.get("input_tokens"),counts.get("output_tokens")
        if all(type(n) is int and n>=0 for n in (a,b)) and a+b>0:
            usage=a,b,(a*ip+b*op)/1e6
        code,answer=_decode(data)
        LOG.info("SeniorAPI v2 requested=%s returned=%s http=200 result=%s input=%s output=%s",
                 model,actual,code,usage[0] if usage else "-",usage[1] if usage else "-")
        if code!="queued":
            return code
        if not guard():
            return "deferred"
        with store._db_lock,store.db:
            if store.is_paused():
                return "deferred"
            title={"scheduler":"Автономность","review":"Проверка теста","loop":"Разбор повтора"}[kind]
            if not owner_cycle.put(store,"audit-"+digest,"report",title+" · "+LABELS[model],
                                   "Совет для независимой проверки.\n"+answer):
                return "delivery"
            store.db.execute("UPDATE settings SET value='queued' WHERE key=?",(key,))
            store.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",(key+":model",model))
        USED=model
        LAST="audit-"+digest
        return "queued"
    except (OSError,http.client.HTTPException,KeyError,TypeError,ValueError) as exc:
        LOG.warning("SeniorAPI v2 requested=%s exception=%s",model,type(exc).__name__)
        return "uncertain"
    finally:
        if sent:
            store.complete_usage_reservation(reservation,model,*(usage or (0,0,ceiling)),uncertain=not usage)
        else:
            store.release_usage_reservation(reservation)


def review(store,kind,evidence,guard=None):
    global USED,LAST
    from . import processes
    guard=guard or (lambda: not store.is_paused())
    if not limits() or store.is_paused() or not guard():
        return "off"
    data=evidence_for(kind,evidence)
    with _LOCK:
        target=configured()
        digest=hashlib.sha256(("v2/"+target+"/"+kind+"/"+data).encode()).hexdigest()[:24]
        key="senior:"+digest
        with store._db_lock:
            row=store.db.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
            if row:
                if row[0]=="queued":
                    saved=store.db.execute("SELECT value FROM settings WHERE key=?",(key+":model",)).fetchone()
                    if saved and saved[0] in LABELS:
                        USED=saved[0]
                        LAST="audit-"+digest
                processes.audit_status(row[0])
                return row[0]
        with processes.track(kind) as action:
            models=list(PRICES) if target==MODEL else [target]
            for model in models:
                code=_send(store,model,kind,data,key,digest,guard)
                if code!="model":
                    break
            processes.audit_status(code)
            action["status"]="done" if code=="queued" else code if code in ("budget","deferred") else "failed"
            return code


def repeated(store,current,previous):
    if current and current==previous and any(current.values()) and limits():
        review(store,"loop",current)
