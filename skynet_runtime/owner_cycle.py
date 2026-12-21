"""Owner-only mail. The allowlist is local code; no text or model response is executable."""
import hashlib
import json
import logging
import re
import threading
from . import owner_plan, owner_web
from .director_core import CONTACT, SECRET, installed_revision

LOG = logging.getLogger("skynet")
PREFIX = "map-outbox:"
BATCH_SIZE = 20
WAKE = threading.Event()
REPORT = re.compile(r"^(?:/report|(?:дай |подготовь |сделай |пришли |нужен |составь )?отч[её]т)(?:[\s:]+(.*))?$",re.I|re.S)


def receipt(store, uid):
    with store._db_lock:
        row = store.db.execute("SELECT value FROM settings WHERE key=?", ("map-ack:"+uid,)).fetchone()
    return row[0] if row else None


def _tracked(item):
    return item.get("type")=="report" and item["id"].startswith(("drift-","bench-","portfolio-"))


def put(store, uid, kind, subject, body, source="Skynet"):
    if not owner_web.configured():
        return False
    record = dict(kind="deliverMail",id=uid,type=kind,source=source,subject=subject,body=body)
    with store._db_lock,store.db:
        raw=json.dumps(record,ensure_ascii=False)
        if _tracked(record):
            ack=receipt(store,uid)
            if ack:
                return ack == hashlib.sha256(raw.encode()).hexdigest()
            pending=store.db.execute("SELECT value FROM settings WHERE key=?", (PREFIX+uid,)).fetchone()
            if pending:
                return pending[0]==raw
        store.db.execute("INSERT OR IGNORE INTO settings VALUES(?,?)",(PREFIX+uid,raw))
    WAKE.set()
    return True


def telegram(store,settings,text,message_id):
    if len(settings.telegram_allowed_user_ids)!=1:
        return None
    if text.casefold()=="/web":
        return owner_web.setup_code()
    from .dev_queue import submit
    receipt=submit(store,text,"Telegram",message_id)
    if receipt is not None:
        return receipt
    match=REPORT.fullmatch(text)
    if not match:
        return None
    body=(match[1] or "Статус сервера").strip() or "Статус сервера"
    if len(body)>3000 or SECRET.search(body) or CONTACT.search(body):
        return "Сократи запрос до 3000 знаков и убери ключи, пароли и контакты."
    if not put(store,"telegram-"+str(message_id),"request",body[:130],body,"Telegram"):
        return "Связь с картой не настроена. Запрос не отправлен."
    return "Запрос поставлен в очередь доставки в «Отчёты». " + (
        "Доставка после снятия паузы." if store.is_paused() else owner_web.ROOT)


def api(data=None):
    status,mime,body=owner_web.upstream("/api/owner?pending" if data is None else "/api/owner",
                                         None if data is None else json.dumps(data,ensure_ascii=False).encode())
    if status not in (200,201) or mime!="application/json":
        raise RuntimeError(f"Map response {status}")
    result=json.loads(body)
    if data and result.get("id")!=data["id"]:
        raise ValueError
    return result


def snapshot(store,query):
    topic=REPORT.fullmatch(query)
    key=(topic[1] or "статус сервера") if topic else query
    key=" ".join(key.casefold().strip(" .!?").split())
    if key in ("статус сервера","сервер","статус системы","состояние системы","состояние сервера","работа сервера"):
        from .release import verify_backup, runtime
        return runtime(store)+"\n"+verify_backup(store)
    if key in ("план","план владельца","о плане","по плану"):
        return owner_plan.panel()
    if key in ("резервная копия","проверка копии","проверь резервную копию"):
        from .release import verify_backup
        return verify_backup(store)
    if key in ("очередь","статус очереди","очередь задач"):
        with store._db_lock:
            counts=dict(store.db.execute("SELECT status,count(*) FROM jobs GROUP BY status"))
        return "Очередь задач за всё время\n"+"\n".join(
            f"{label} · {counts.get(status,0)}" for status,label in (
                ("queued","В ожидании"),("running","В работе"),("done","Завершено"),("failed","Ошибки")))
    return None


def flush(store):
    with store._db_lock:
        rows = store.db.execute(
            "SELECT key,value FROM settings WHERE key GLOB 'map-outbox:*' ORDER BY rowid LIMIT ?",
            (BATCH_SIZE + 1,)).fetchall()
    deferred = []
    for key, value in rows[:BATCH_SIZE]:
        if store.is_paused():
            break
        try:
            item=json.loads(value)
            api(item)
        except Exception as exc:
            LOG.warning("Owner mail deferred type=%s",type(exc).__name__)
            deferred.append((key, value))
            continue
        with store._db_lock,store.db:
            removed=store.db.execute("DELETE FROM settings WHERE key=? AND value=?",(key,value))
            if removed.rowcount and _tracked(item):
                store.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",
                                 ("map-ack:"+item["id"],hashlib.sha256(value.encode()).hexdigest()))
                from .dev_engine import WAKE as next_step
                next_step.set()
    if deferred and len(rows) > BATCH_SIZE:
        # Move failed items behind waiting mail in one transaction. Reuse the
        # original delivery ID and never overwrite a concurrent replacement.
        with store._db_lock, store.db:
            for item in deferred:
                removed = store.db.execute("DELETE FROM settings WHERE key=? AND value=?", item)
                if removed.rowcount:
                    store.db.execute("INSERT INTO settings(key,value) VALUES(?,?)", item)


def inspect_release(store):
    """One verified report per installed revision. Independent of any blocked plan entry."""
    sha=installed_revision()
    if not sha:
        return
    key="map-audit:v1:"+sha
    with store._db_lock:
        if store.db.execute("SELECT 1 FROM settings WHERE key=?",(key,)).fetchone():
            return
    checks=(("/",b"inbox.js"),("/inbox.js",b"reportRequest"),("/api/owner?mail",b'"items"'),
            ("/api/owner",b'"drafts"'),("/agenda.json",b'"tasks"'))
    for path,marker in checks:
        status,mime,body=owner_web.upstream(path)
        if status!=200 or marker not in body:
            LOG.warning("Portal check pending path=%s status=%s mime=%s",path,status,mime)
            return
    from .release import verify_backup
    backup=verify_backup(store)
    if "проверена" not in backup:
        LOG.warning("Portal audit waiting for verified backup")
        return
    if store.is_paused():
        return
    data=dict(kind="deliverMail",type="report",id="release-"+sha,source="Skynet",
              subject="Проверка запуска · "+sha[:10],
              body="Railway запустил "+sha[:12]+". Сервер получил карту, интерфейс отчётов, очередь правок и план. "
                   "Вход владельца и получение кода через Telegram проверяются отдельно.\n"+backup)
    api(data)
    with store._db_lock,store.db:
        store.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",(key,store.now()))
    LOG.info("Owner portal verified revision=%s assets=5 backup=ok report=delivered",sha[:12])


def step(store):
    if store.is_paused():
        return
    flush(store)
    pending=api()["requests"]
    for request in pending:
        if store.is_paused():
            return
        if request["id"].startswith("dev-"):
            continue
        result=snapshot(store,request["body"])
        if result:
            api(dict(kind="deliverMail",type="report",request=True,id=request["id"],
                     source=request["source"],subject=request["subject"],body=result))
    if not store.is_paused():
        inspect_release(store)


def monitor(store):
    while True:
        WAKE.clear()
        try:
            step(store)
            from .finance_snapshot import sync_usage
            try:
                sync_usage(store, api)
            except Exception as exc:
                LOG.warning("Owner usage sync deferred type=%s", type(exc).__name__)
        except Exception as exc:
            LOG.warning("Owner cycle retry type=%s status=%s",type(exc).__name__,
                        str(exc)[-3:] if str(exc).startswith("Map response ") else "unknown")
        WAKE.wait(60)


def planned_jobs(store,settings):
    from .plan_checks import tick
    delay=threading.Event()
    while True:
        try:
            tick(store,settings,api)
        except Exception as exc:
            LOG.warning("Plan monitor unavailable type=%s",type(exc).__name__)
        delay.wait(20)


def start(store,settings):
    if not owner_web.configured() or len(settings.telegram_allowed_user_ids)!=1:
        return
    from . import direct_chat
    from .director_pr import monitor as director_loop
    from .dev_engine import monitor as experiments
    threading.Thread(name="development",target=experiments,args=(store,settings),daemon=True).start()
    threading.Thread(name="director-pr",target=director_loop,args=(store,settings),daemon=True).start()
    owner, = settings.telegram_allowed_user_ids
    LOG.info("Owner dialogue configured=%s access=%s paused=%s",
             direct_chat.ready(settings), bool(store.chat_access(owner)),store.is_paused())
    threading.Thread(name="plan-checks",target=planned_jobs,args=(store,settings),daemon=True).start()
    for name,target in (("owner-portal",owner_web.serve),("owner-mail",monitor)):
        threading.Thread(name=name,target=target,args=(store,settings) if name=="owner-portal" else (store,),daemon=True).start()
