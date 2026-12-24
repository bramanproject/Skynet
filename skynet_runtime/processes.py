"""One telemetry source for the owner portal, local chat and Railway logs."""
import hashlib
import hmac
import logging
import os
import re
import threading
import time
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone

from . import director_core

LOG = logging.getLogger("skynet")
NAMES = {
    "audit_local":"Выполнение плана аудита",
    "controls":"Испытания склейки двух фрагментов",
    "submit_controls":"Черновик тестов монтажных склеек",
    "verify_controls":"Проверка тестов и контейнера GitHub",
    "report_controls":"Подтверждение доставки результата",
    "dispatch":"Независимая проверка порядка выполнения",
    "prospects":"Разовые проекты и проверка примеров",
    "delivery":"Проверка готовности услуг", "cadence":"Контроль дрейфа на сервере",
    "project_rss":"Чтение проектов", "source_collect":"Сбор источников",
    "work_probe":"Анализ спроса", "deepseek_chat":"Диалог Telegram",
    "desk_review":"Мастерская", "owner_prompt":"Поручение", "owner_brief":"Сводка",
    "director_trial":"Планирование", "opportunity_review":"Оценка проекта",
    "fetch_url":"Чтение страницы", "evidence_digest":"Обзор источников",
    "daily_research":"Исследование", "web":"Веб-чат", "build":"Разбор результатов",
    "github":"Сверка GitHub", "review":"Советник · проверка кода",
    "loop":"Советник · диагностика", "pilot":"Подготовка PR",
    "media":"Липсинк · испытания", "classifier":"Обучение классификатора",
    "quality":"Оценка доставки диалогов", "hypothesis":"DeepSeek · гипотеза", "challenge":"DeepSeek · критика", "resolve":"Astra · разбор противоречия",
    "verify":"DeepSeek · проверка совета", "benchmark":"Сравнение вариантов", "validate":"Независимое испытание",
    "queue":"Оптимизация очерёдности", "drift":"Поиск постепенного рассинхрона",
    "matrix":"Испытания переходов",
    "generate":"Подготовка функции дрейфа", "publish":"Черновик детектора в GitHub",
    "checks":"Проверка CI черновика", "handoff":"Отчёт по черновику",
    "isolation":"Проверка путей и веток", "routing":"Актуальность маршрутов",
    "identity":"Изменение критерия плана",
    "proposal":"Разработка · новый тест", "job":"Задание очереди"
}
LOCK = threading.Lock()
RECENT = deque(maxlen=100)
ACTIVE = {}
AUDIT = ""
SEQ = 0


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def signed(raw, signature):
    key = os.getenv("SKYNET_BRIDGE","")
    return (len(key)>=40 and re.fullmatch(rb"[0-9]{10}",raw)
            and abs(time.time()-int(raw))<30 and re.fullmatch("[a-f0-9]{64}",signature)
            and hmac.compare_digest(signature,hmac.new(key.encode(),b"process-v1\n"+raw,hashlib.sha256).hexdigest()))


def audit_status(code):
    global AUDIT
    if code in ("queued","budget","uncertain","deferred","auth","quota","model","provider","rate","truncated","filtered","invalid","mismatch","delivery","parameters"):
        AUDIT=code
        LOG.info("SeniorAudit v1 result=%s",code)


@contextmanager
def track(kind, jid=0):
    global SEQ
    code=kind if kind in NAMES else "job"
    start=time.monotonic()
    with LOCK:
        SEQ+=1
        seq=SEQ
        item=dict(seq=seq,code=code,label=NAMES[code],job=jid,at=now(),status="running")
        ACTIVE[seq]=item
    LOG.info("ProcessEvent v1 seq=%d kind=%s job=%d state=running",seq,code,jid)
    result={"status":"done","checks":0}
    try:
        yield result
    except BaseException:
        result["status"]="failed"
        raise
    finally:
        status=result["status"] if result["status"] in ("done","failed","deferred","blocked","opened","budget","queued") else "failed"
        elapsed=round((time.monotonic()-start)*1000)
        with LOCK:
            ACTIVE.pop(seq,None)
            RECENT.appendleft(dict(item,at=now(),status=status,ms=elapsed,checks=int(result["checks"])))
        LOG.info("ProcessEvent v1 seq=%d kind=%s job=%d state=%s ms=%d checks=%d",
                 seq,code,jid,status,elapsed,result["checks"])


def snapshot(store,settings=None):
    from . import senior,director_pr,owner_plan,dev_engine,autonomy
    from .main import WORKER_COUNT
    with store._db_lock:
        paused=store.is_paused()
        allowed=bool(settings and len(settings.telegram_allowed_user_ids)==1 and owner_plan.director_ready()
                     and director_pr.policy(store,next(iter(settings.telegram_allowed_user_ids))))
        queued=store.db.execute("SELECT COUNT(*) FROM jobs WHERE status='queued'").fetchone()[0]
        leased=store.db.execute("SELECT COUNT(*) FROM jobs WHERE status='running'").fetchone()[0]
        jobs=[dict(job=r[0],label=NAMES.get(r[1],"Задание очереди"),status=r[2],at=r[3])
              for r in store.db.execute("SELECT id,kind,status,finished_at FROM jobs WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT 20")
              if r[2] in ("done","failed","dead_letter")]
        pr=director_pr.load(store) if owner_plan.enabled() else {}
        reviewed=store.db.execute("SELECT count(*) FROM settings WHERE key GLOB 'senior:*' AND value='queued'").fetchone()[0]
        stage=pr.get("stage","waiting")
        if stage not in ("creating","committed","opened","blocked"):
            stage="waiting"
        number=pr.get("number")
        draft=dev_engine.state(store) if owner_plan.enabled() else {}
        draft_number=draft.get("number")
        draft_state=draft.get("stage")
        if draft_state not in ("creating","committed","opened"):
            draft_state="waiting"
    with LOCK:
        active=list(ACTIVE.values())
        recent=list(RECENT)
    seen={x["job"] for x in recent+active}
    recent.extend(x for x in jobs if x["job"] not in seen)
    recent.sort(key=lambda x:x["at"],reverse=True)
    workers=sum(t.name.startswith("skynet-worker-") and t.is_alive() for t in threading.enumerate())
    cycle=autonomy.VIEW
    if not owner_plan.enabled():
        # Historical draft records stay intact for a rollback to their own branch.
        cycle = dict(cycle, pr=None, head="")
    from . import council
    labs=[council.snapshot(store,k) for k in council.LABEL]
    quality=autonomy.read(store,"plan:quality")
    with store._db_lock:
        saved=store.db.execute("SELECT value FROM settings WHERE key='council:last-model'").fetchone()
        if not saved:
            saved=store.db.execute("SELECT value FROM settings WHERE key GLOB 'senior:*:model' ORDER BY rowid DESC LIMIT 1").fetchone()
    model=senior.USED or (saved[0] if saved else "")
    if os.getenv("RAILWAY_GIT_BRANCH")=="main" and os.getenv("SKYNET_SELF_BUILD")=="v1":
        # Historical council decisions are not proof that the current director answered.
        model=senior.MODEL if senior.USED==senior.MODEL else ""
    status=AUDIT or ("queued" if model else "ready")
    return dict(at=now(),sha=director_core.installed_revision()[:12],paused=paused,
                development=allowed and not paused,workers=workers,capacity=WORKER_COUNT,
                queued=queued,leased=leased,active=active,recent=recent[:60],pilot=stage,
                pr=number if type(number) is int and number>0 else None,
                draft=draft_state,draftPR=draft_number if type(draft_number) is int and draft_number>0 else None,
                senior=status if senior.limits() else "off",reviews=reviewed,cycle=cycle,quality={k:quality[k] for k in ("total","delivered","failed","positive","negative","at") if k in quality},labs=[x for x in labs if x],
                model=senior.LABELS.get(model,""),requestedModel=senior.LABELS.get(senior.configured(),""))


def work_summary(work):
    if not work:
        return ""
    progress="По аудиту выполнено действий %d из %d. " % (work["done"],work["total"])
    if work["blocked"]:
        progress += "Заблокировано %d, ждут зависимостей %d. " % (len(work["blocked"]),work["held"])
    if work["unique"] is None:
        return progress+"Сверка CRM не завершена. "
    if not work["fresh"]:
        return progress+"Свежих источников нет. Число доступных заказов неизвестно. "
    return progress+("Свежих источников %d из %d. В CRM уникальных карточек %d, повторов %d. "
                     "Подходят по проверенной услуге %d. Это не подтверждённые заказы. " %
                     (work["fresh"],work["sources"],work["unique"],work["duplicates"],work["ready"]))


def summary(data):
    cycle=data.get("cycle",{})
    progress=sum(s["state"]=="done" for s in cycle.get("steps",[]))
    labs=data.get("labs",[])
    follow_up={"review":"Нужна независимая проверка кода.",
               "repair":"Есть сбой для разбора разработчиком.",
               "handler":"В плане есть поручение без исполнителя.",
               "extend":"Испытания закончены. Следующий шаг выбирает фоновый разработчик."}
    info={"review":"Ожидается независимая проверка черновика.",
          "running":"Этапы выполняются.","blocked":"Есть препятствие, подробности в мониторе.",
          "retry":"Ожидается повторная проверка.","sync":"Ожидается совпадение плана и версии сервера."}
    return ("Очередь "+("на паузе" if data["paused"] else "включена")+
            ". Исполнители %d/%d. Выполняется операций %d, в очереди %d. " %
            (data["workers"],data["capacity"],len(data["active"]),data["queued"])+
            ("Аудит · следующий шаг №%s. %s. " % (cycle["brief"]["number"],cycle["brief"]["goal"])
             if cycle.get("brief") and data["development"] and not data["paused"] else "")+
            (work_summary(cycle.get("work")) if data["development"] and not data["paused"] else "")+
            ("Серверная разработка разрешена. " if data["development"] else "Разработка приостановлена или недоступна. ")+
            ("Директор открыл PR №%d. Это не подтверждение выпуска. " % data["pr"] if data["pr"] else "")+
            ("Новый тест липсинка · PR №%d. " % data["draftPR"] if data["draftPR"] else "")+
            ("Разработка · %d из %d этапов на этой версии. " % (progress,len(cycle.get("steps",[]))))+
            ("Детектор дрейфа включён в сборку. " if cycle.get("integrated") else
             "Детектор дрейфа · PR №%d. " % cycle["pr"] if cycle.get("pr") else "")+
            ("Без обработчика · %d. " % cycle["unsupported"] if cycle.get("unsupported") else "")+
            ("Завершено экспериментов с моделями · %d. " % sum(x["phase"]=="complete" for x in labs))+
            follow_up.get(cycle.get("next",{}).get("action"),info.get(cycle.get("reason"),"Нет готовых шагов."))+" "+
            "".join(x["label"]+" · "+str(x["cases"])+" контрольных случаев. " for x in cycle.get("studies",[]))+
            (data.get("model") or data.get("requestedModel") or "Советник")+" · "+("выключен" if data["senior"]=="off" else
            "статус "+data["senior"]+", рекомендаций за всё время "+str(data["reviews"]))+
            ". Подробности в «Мониторинге процессов». Чат и фоновые исполнители работают отдельно.")


def report(store,settings,stop):
    last_audit = None
    while not stop.is_set():
        try:
            d=snapshot(store,settings)
            cycle=d.get("cycle",{})
            follow=cycle.get("next")
            if follow and d["development"]:
                brief=cycle.get("brief")
                signal=(d["sha"],brief["version"],brief["number"],brief["area"]) if brief else None
                if signal and signal != last_audit:
                    LOG.info("AuditNext v1 sha=%s version=%s step=%03d area=%s",*signal)
                last_audit=signal
                steps=cycle["steps"]
                LOG.info("PlanNext v1 sha=%s action=%s area=%s done=%d total=%d unsupported=%d waiting=%d pr=%s studies=%s",
                         d["sha"],follow["action"],follow["area"],sum(s["state"]=="done" for s in steps),
                         len(steps),follow["unsupported"],follow["waiting"],cycle.get("pr") or 0,
                         [(x["topic"],x["seed"],x["example"]) for x in cycle.get("studies",[])])
            else:
                last_audit=None
            LOG.info("ProcessMonitor v1 sha=%s paused=%s development=%s workers=%d/%d active=%s queued=%d leased=%d pilot=%s pr=%s senior=%s reviews=%d",
                     d["sha"],d["paused"],d["development"],d["workers"],d["capacity"],
                     ",".join(x["code"] for x in d["active"]) or "idle", d["queued"],d["leased"],d["pilot"],d["pr"],d["senior"],d["reviews"])
        except Exception as error:
            LOG.warning("ProcessMonitor unavailable type=%s",type(error).__name__)
        stop.wait(30)
