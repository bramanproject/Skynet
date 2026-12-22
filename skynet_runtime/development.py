"""Fixed diagnostic records for a read-only handoff. Log content never becomes code."""
import hashlib
import json
import logging
import re
import sqlite3

from .director_core import installed_revision
from .ideas import PROJECT_FEEDS

LOG = logging.getLogger("skynet")
KEY = "dev-signal:v1"
TASKS = {
    "reader": "Исправить сбой контрольных тестов чтения лент",
    "lab": "Восстановить проверку модели",
    "coverage": "Проверить доступность свежих разовых проектов",
    "precision": "Сократить ложные совпадения классификатора",
    "recall": "Проверить пропущенные темы",
    "observe": "Собрать новые наблюдения",
}
ALERTS = {
    "github": "GitHub дважды отказал при чтении рабочей ветки. Проверь срок действия ключа, доступ к репозиторию и наличие ветки. Права записи не нужны.",
    "deepseek": "DeepSeek отклонил ключ личного диалога. Проверь его в кабинете DeepSeek и настройку в Railway.",
    "balance": "DeepSeek сообщил о недостаточном балансе. Проверь баланс в кабинете. Автопополнения нет.",
}


def select(data):
    checks = data.get("engineering",{})
    failed = sum(len(x["failed"]) for x in checks.get("checks",{}).values())
    if failed or checks.get("unavailable"):
        return "reader",failed
    report = data.get("text_lab")
    if not report or report.get("cycle_error"):
        return "lab",1
    market = data.get("ideas") or {}
    if "projects" in market:
        # Never infer a project drought from vacancies or from an unobserved feed.
        # Check only confirmed problems, not every transient empty response.
        empty = sum(k in PROJECT_FEEDS and (check["reason"]=="format" or
                    market["project_feeds"].get(k)==0)
                    for k,check in checks.get("checks",{}).items())
        if not market["projects"] and empty:
            return "coverage",empty
    elif not market.get("examined"):
        # Snapshots written by older versions have no separate denominators.
        empty = sum(k in PROJECT_FEEDS and v["reason"] in ("empty","stale","format")
                    for k,v in checks.get("checks",{}).items())
        if empty:
            return "coverage",empty
    cycle = report.get("cycle")
    if cycle:
        selected = "after" if cycle["approved"] else "before"
        rows = [x[selected] for x in cycle["scores"].values()]
    else:
        rows = [report["candidate"]]
    false = sum(x["false"]+x["wrong"] for x in rows)
    missed = sum(x["missed"] for x in rows)
    return ("precision",false) if false else ("recall",missed) if missed else ("observe",0)


def mentor_signal(data):
    """Independent of the top task so a dry feed cannot hide a failed gate."""
    checks = data.get("engineering",{})
    reader = int(bool(checks.get("unavailable")))
    coverage = 0
    for feed,item in checks.get("checks",{}).items():
        if item.get("failed"):
            reader += len(item["failed"])
        elif feed in PROJECT_FEEDS and item.get("escalated"):
            coverage += 1
    report = data.get("text_lab",{})
    cycle = report.get("cycle",{})
    lab = int(not report or bool(report.get("cycle_error")) or
              report.get("shadow") is False or cycle.get("approved") is False)
    # Report residual errors of the selected model, even after a partial gain.
    selected = "after" if cycle.get("approved") else "before"
    precision = sum(row[selected]["false"] for row in cycle.get("scores", {}).values())
    return dict(reader=reader,coverage=coverage,lab=lab,precision=precision)


def _due(store, record, stamp):
    row = store.db.execute("SELECT value FROM settings WHERE key=?", (KEY,)).fetchone()
    cached = json.loads(row[0]) if row else {}
    prior = cached.get("record", {})
    # Older snapshots published both signals on the same clock.
    primary_at = cached.get("at", 0)
    mentor_at = cached.get("mentor_at", primary_at)
    primary_due = (any(prior.get(k) != record[k] for k in ("sha", "code", "count"))
                   or stamp - primary_at >= 3600)
    before, after = prior.get("mentor", {}), record["mentor"]
    mentor_due = ((any(before.values()) or any(after.values()))
                  and (prior.get("sha") != record["sha"] or before != after
                       or stamp - mentor_at >= 3600))
    return primary_due, mentor_due, primary_at, mentor_at


def _record(data, revision):
    if not data.get("enabled") or data.get("revision") != revision:
        return None
    if data.get("engineering", {}).get("pending"):
        return None
    code, count = select(data)
    return dict(sha=revision, code=code, count=count, mentor=mentor_signal(data))


def publish(store,settings,now):
    from .workshop import state
    if len(settings.telegram_allowed_user_ids)!=1 or store.is_paused():
        return
    owner, = settings.telegram_allowed_user_ids
    revision = installed_revision()
    if not re.fullmatch("[0-9a-f]{40}",revision):
        return
    stamp = int(now.timestamp())
    with store._db_lock:
        record = _record(state(store, owner), revision)
        if record is None:
            return
        primary_due, mentor_due, _, _ = _due(store, record, stamp)
        if not primary_due and not mentor_due:
            return

    # Replay depends only on the installed code. Compute it outside SQLite,
    # at most once even if the primary switches to precision during the check.
    digest = None
    for _ in range(2):
        if primary_due and record["code"] == "precision" and digest is None:
            from .reproduce import source
            digest = hashlib.sha256(source().encode()).hexdigest()
        with store._db_lock, store.db:
            store.db.execute("BEGIN IMMEDIATE")
            if store.is_paused():
                return
            data=state(store,owner)
            if data.get("feed_stamp"):
                from .workshop import _FeedSnapshot
                feeds=_FeedSnapshot(store)
                for feed in data["feed_stamp"][0]:
                    observed=feeds.market_state(feed)
                    if (observed.get("status")=="running" and feed in PROJECT_FEEDS
                            and 0<=stamp-observed.get("attempt",0)<300):
                        return
                if feeds.fingerprint()!=data["feed_stamp"]:
                    return
            record = _record(data, revision)
            if record is None:
                return
            primary_due, mentor_due, primary_at, mentor_at = _due(store, record, stamp)
            if not primary_due and not mentor_due:
                return
            if primary_due and record["code"] == "precision" and digest is None:
                continue
            saved = dict(record=record, at=stamp if primary_due else primary_at,
                         mentor_at=stamp if mentor_due else mentor_at)
            result = store.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (KEY,json.dumps(saved)))
            if result.rowcount != 1:
                raise sqlite3.IntegrityError("Signal state not saved")
        break
    else:
        return

    code, count, mentor = record["code"], record["count"], record["mentor"]
    if code != "precision":
        digest = "none"
    if mentor_due:
        LOG.info("MentorSignal v1 sha=%s reader=%d coverage=%d lab=%d precision=%d",
                 revision,mentor["reader"],mentor["coverage"],mentor["lab"],mentor["precision"])
    if primary_due:
        LOG.info("DevSignal v1 sha=%s code=%s count=%d replay=%s",revision,code,count,digest)


def panel(store,settings,owner):
    from .workshop import state
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError
    data = state(store,owner)
    if not data.get("enabled") or store.is_paused():
        return "Мастерская на паузе."
    if data.get("revision")!=installed_revision():
        return "Ожидаю первую проверку новой версии."
    if data.get("engineering", {}).get("pending"):
        return "Ленты обновились во время сверки. Повторю проверку в следующем цикле."
    code,count = select(data)
    mentor = mentor_signal(data)
    details = ""
    market = data.get("ideas") or {}
    if code == "coverage" and market.get("project_health"):
        from .source_audit import describe
        details = "На момент проверки мастерской\n" + describe(market) + "\n"
    from .department_briefs import current
    for brief in current(data,installed_revision()):
        details += "Задание · "+brief["goal"]+". "+brief["test"]+".\n"
    from . import director_pr, senior
    stage = director_pr.load(store).get("stage","waiting")
    details += "PR директора · "+stage+" · API аудитора "+("настроен" if senior.limits() else "выключен")+". /dev текст — поручение по разработке.\n"
    review = ("Для независимого разбора — "+", ".join(f"{k} {v}" for k,v in mentor.items() if v)
              if any(mentor.values()) else "Запросов на независимую проверку нет.")
    return (f"Приоритет сервера · {TASKS[code]}. Показатель {code} — {count}.\n"
            f"{details}{review}\nЛокальная проверка после фоновых задач. Внешний разбор при обновлении PR или резервном запуске. "
            "Сигнал не подтверждает получение ответа. "
            "Автоматическая установка выключена.")


def access(store,settings,provider,status):
    """One durable private notice per incident, cleared only by verified recovery."""
    if (provider not in ("github","deepseek") or len(settings.telegram_allowed_user_ids)!=1
            or not settings.telegram_ready or store.is_paused()):
        return
    owner, = settings.telegram_allowed_user_ids
    if type(owner) is not int or owner<=0:
        return
    key = f"dev-access:v1:{provider}:{owner}"
    with store._db_lock,store.db:
        store.db.execute("BEGIN IMMEDIATE")
        if store.is_paused():
            return
        row = store.db.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
        if status==200:
            if row:
                store.db.execute("DELETE FROM settings WHERE key=?",(key,))
            return
        if provider=="github" and status in (401,404):
            reason = provider
        elif provider=="deepseek" and status in (401,402):
            reason = "balance" if status==402 else provider
        else:
            return
        if row and row[0]==reason:
            return
        if provider=="github" and not row:
            store.db.execute("INSERT INTO settings VALUES(?,?)",(key,"retry"))
            return
        message = "Skynet · нужна помощь\n"+ALERTS[reason]+"\nКлючи в чат не отправляй."
        now = store.now()
        job = store.db.execute(
            "INSERT INTO jobs(kind,payload,status,created_at,finished_at,result,owner_telegram_user_id) "
            "VALUES('access_notice','{}','done',?,?,?,?)",(now,now,reason,owner)).lastrowid
        store.db.execute("INSERT INTO notification_outbox(job_id,recipient,part,message,available_at) "
                         "VALUES(?,?,0,?,?)",(job,owner,message,now))
        store.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",(key,reason))


def observe_access(store,settings,provider,status):
    try:
        access(store,settings,provider,status)
    except Exception as exc:
        LOG.warning("Owner notice unavailable type=%s",type(exc).__name__)
