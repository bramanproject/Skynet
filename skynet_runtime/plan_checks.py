"""Finite, local plan actions. No external payload, command, URL or path is an input."""
import hashlib
import json
import logging
import os
import tempfile
import threading
from contextlib import closing
from datetime import datetime,timezone
from pathlib import Path
from . import owner_plan
from .backup import _readonly, restore_to_new_file, verify_database
from .director_core import installed_revision

LOG=logging.getLogger("skynet")
_LOCK=threading.Lock()


def recovery(store,settings):
    day=datetime.now(timezone.utc).date().isoformat()
    folder=store.path.parent/"backups"
    if folder.is_symlink():
        raise ValueError
    source=folder/f"skynet-{day}.sqlite3"
    # Temporary private copy only. Never open the live database as destination.
    with tempfile.TemporaryDirectory(dir=folder,prefix=".restore-check-") as tmp:
        path=restore_to_new_file(source,Path(tmp)/"restored.sqlite3")
        with closing(_readonly(path)) as db:
            verify_database(db)
            tables={row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"settings","jobs","events"} <= tables:
                raise ValueError
            version=db.execute("PRAGMA user_version").fetchone()[0]
    return (f"Копия за {day} UTC восстановлена в отдельный временный файл. "
            f"Схема {version}. Проверены целостность, внешние ключи и наличие таблиц заданий, событий и настроек. "
            "Временная копия удалена. Рабочая база не заменялась.")


def sources(store,settings):
    from .source_audit import run
    owner,=settings.telegram_allowed_user_ids
    return run(store,settings,owner)


ACTIONS={"restore-check":recovery,"sources-check":sources}


def signature(task):
    spec=[task.get(k) for k in ("id","source","title","operation","after","check")]
    return hashlib.sha256(json.dumps(spec,ensure_ascii=False).encode()).hexdigest()[:24]


def eligible(plan):
    return {t["id"]:t for t in owner_plan.ordered(plan,False)
            if t.get("source")=="chat" and isinstance(t.get("operation"),str)
            and t["operation"] in ACTIONS and isinstance(t.get("after",""),str)}


def tick(store,settings,send):
    if not _LOCK.acquire(False):
        return
    try:
        _tick(store,settings,send)
    finally:
        _LOCK.release()


def _route_ready(data):
    # Local fixtures have no deployment metadata. A deployed branch must
    # identify its route explicitly, including on restarts and rollbacks.
    branch = os.getenv("RAILWAY_GIT_BRANCH")
    if branch is None and "RAILWAY_GIT_COMMIT_SHA" not in os.environ:
        return True
    if branch == owner_plan._BRANCH:
        return (owner_plan.enabled() and getattr(data, "branch", None) == branch)
    revision = installed_revision()
    return (branch == "main" and owner_plan.main_connected() and bool(revision)
            and getattr(data, "branch", None) == branch
            and getattr(data, "revision", None) == revision)


def _tick(store,settings,send):
    data=owner_plan.current()
    if store.is_paused() or getattr(data,"cached",False) or not _route_ready(data):
        return
    if owner_plan.plan_connected() and not getattr(data,"stamp",None):
        return
    if getattr(data,"stamp",None) and not 0 <= (datetime.now(timezone.utc)-datetime.fromisoformat(data.stamp)).total_seconds()<900:
        return
    rows=eligible(data)
    with store._db_lock:
        results=dict(store.db.execute("SELECT key,value FROM settings WHERE key GLOB 'local-result:*'"))
    def key(t):
        return "local-result:"+signature(t)
    for task in rows.values():
        if task["status"] not in owner_plan.ACTIVE or store.is_paused():
            continue
        dependency=task.get("after")
        if dependency:
            dep=rows.get(dependency)
            if not dep or dep["status"]=="blocked" or results.get(key(dep))!="delivered":
                continue
        k=key(task)
        pending=results.get(k)
        if pending=="delivered":
            continue
        try:
            if pending is None:
                body=ACTIONS[task["operation"]](store,settings)
                if not body or len(body)>12000:
                    raise ValueError
                payload=dict(kind="deliverMail",type="report",source="Skynet",id="check-"+signature(task),
                             subject=task["title"],body=body+"\n\nВерсия · "+(installed_revision()[:12] or "локально"))
                pending=json.dumps(payload,ensure_ascii=False)
                with store._db_lock,store.db:
                    store.db.execute("INSERT INTO settings VALUES(?,?)",(k,pending))
            latest=owner_plan.current()
            if (store.is_paused() or getattr(latest,"cached",False) or latest!=data
                    or not _route_ready(latest)):
                return
            send(json.loads(pending))
            with store._db_lock,store.db:
                store.db.execute("UPDATE settings SET value='delivered' WHERE key=? AND value=?",(k,pending))
            LOG.info("PlanCheck v1 operation=%s proof=%s delivered=1",task["operation"],signature(task))
            return
        except Exception as exc:
            LOG.warning("Plan check pending operation=%s type=%s",task["operation"],type(exc).__name__)
            # A failed check must never unblock its dependants or starve unrelated work.
