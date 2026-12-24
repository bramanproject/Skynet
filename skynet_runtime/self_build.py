"""Bounded server-side compiler for the private sales assistant.

The only output language is offer_rules. No repository, shell, installer,
permissions, contact details, prices or outbound messages in the language.
The supervisor wakes after a verified backup and a fresh plan read. A lost
provider response is not a license to buy a second response.
"""
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
import secrets
import threading
import time

from . import build_models, dev_engine, offer_rules as rules, owner_plan
from .director_core import installed_revision

TOPICS = ("CRM", "Таблицы")
LOG = logging.getLogger("skynet")
_LOCK = threading.Lock()
_RETRY = {"budget":3600, "off":3600, "rate":1800, "deferred":300, "provider":900,
          "auth":21600, "quota":21600, "parameters":21600, "model":21600}


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",",":")).encode()).hexdigest()


def _key(topic):
    return "self-build:v1:" + _digest([installed_revision(), rules.specification(topic)])


def _read(store, key):
    with store._db_lock:
        row = store.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else None


def _encode(value):
    return json.dumps(value, sort_keys=True, separators=(",",":"))


def _save(store, key, old, new):
    with store._db_lock, store.db:
        if old is None:
            return bool(store.db.execute("INSERT OR IGNORE INTO settings VALUES(?,?)",
                                         (key, _encode(new))).rowcount)
        return bool(store.db.execute("UPDATE settings SET value=? WHERE key=? AND value=?",
                                     (_encode(new), key, _encode(old))).rowcount)


def _enabled(store):
    return (os.getenv("SKYNET_SELF_BUILD") == "v1" and owner_plan.main_connected()
            and bool(installed_revision()) and not store.is_paused())


def _attempt(store, task, role, packet, guard):
    """Claim and commit before any possible network effect, including after a crash."""
    key = task + ":" + role
    old = _read(store, key)
    fingerprint = _digest(packet)
    if old is not None:
        if old["input"] != fingerprint:
            return "changed", None
        code = old["code"]
        if code not in _RETRY or time.time() < old["after"] or old["attempt"] >= 3:
            return code, old.get("value")
    if not guard():
        return "stopped", None
    claim = dict(input=fingerprint, code="uncertain", attempt=old["attempt"]+1 if old else 1)
    if not _save(store,key,old,claim):
        return "busy", None
    try:
        code, value = build_models.call(store,role,packet,guard)
    except Exception:
        LOG.warning("SelfBuild v1 role=%s status=uncertain", role)
        return "uncertain", None
    result = dict(claim, code=code, after=int(time.time())+_RETRY.get(code,0),
                  value=value if code=="done" else None)
    if not _save(store,key,claim,result) or not guard():
        return "stopped", None
    return code, result["value"]


def _verified(topic, pair, verdict):
    choice = verdict["choice"]
    mask = verdict["witness"]
    if choice not in ("a", "b") or type(mask) is not int or not 0 <= mask < 16:
        return False
    other = "b" if choice=="a" else "a"
    expected = dict(rules.cases(topic))[mask]
    return (rules.evaluate(topic, pair[choice]) == 16 and rules.evaluate(topic,pair[other]) < 16
            and rules.dispatch(topic,pair[choice],mask) == expected
            and rules.dispatch(topic,pair[other],mask) != expected)


def active_program(store, topic):
    """Revalidate the stored proof and every input before use. No network."""
    if topic not in TOPICS or not _enabled(store) or not owner_plan.director_ready():
        return None
    key = _key(topic)
    receipt = _read(store,key)
    if not receipt or not dev_engine.permitted(store,receipt["owner"]):
        return None
    pair, verdict = receipt["pair"], receipt["verdict"]
    if receipt["seal"] != _digest([key, receipt["owner"], pair, verdict]) or not _verified(topic,pair,verdict):
        return None
    return rules.validate(topic,pair[verdict["choice"]])


def _develop(store, topic, owner, guard):
    key = _key(topic)
    if _read(store,key) is not None:
        return "retained" if active_program(store,topic) is not None else "recheck"
    spec = rules.specification(topic)
    status, design = _attempt(store,key,"design",dict(spec=spec),guard)
    if status != "done":
        return "design_" + status
    status, answer = _attempt(store,key,"build",dict(spec=spec, focus=design["focus"]),guard)
    if status not in ("done", "invalid", "off", "model", "parameters"):
        return "build_" + status
    draft = answer["rules"] if status=="done" else []
    score = rules.evaluate(topic,draft)
    author = "flash" if score==16 else "local"
    if score < 16:
        # Generate from the acceptance matrix, never silently pass a wrong draft.
        good = rules.synthesize(topic)
        bad = draft if draft else good[1:]
    else:
        good = draft
        # Seed one real failure, even when there are redundant rules.
        bad = [r for r in good if r[2] != good[0][2]]
        if rules.evaluate(topic,bad)==16:
            bad = [r for r in good if r[2] != "email"]
    if rules.evaluate(topic,good)!=16 or rules.evaluate(topic,bad)==16:
        return "indistinguishable"
    if not guard():
        return "stopped"
    split = key + ":shuffle"
    if _read(store,split) is None:
        _save(store,split,None,secrets.randbelow(2))
    a,b = (good,bad) if _read(store,split) else (bad,good)
    pair = dict(a=a,b=b)
    status, verdict = _attempt(store,key,"review",dict(spec=spec, **pair),guard)
    if status != "done":
        return "review_" + status
    if not _verified(topic,pair,verdict):
        return "disagreement"
    receipt = dict(owner=owner, pair=pair, verdict=verdict, author=author,
                   seal=_digest([key,owner,pair,verdict]))
    with store._db_lock:
        if not guard() or not _save(store,key,None,receipt):
            return "stopped"
    loaded = active_program(store,topic)
    if loaded != good:
        return "recheck"
    LOG.info("SelfBuild v1 sha=%s area=%d status=active author=%s baseline=%d draft=%d passed=16 "
             "control=%d witness=%d program=%s", installed_revision(), TOPICS.index(topic),author,
             rules.evaluate(topic,[]),score,rules.evaluate(topic,bad),verdict["witness"],_digest(good)[:16])
    return "active"


def cycle(store, settings):
    if not _enabled(store) or not settings.telegram_ready or len(settings.telegram_allowed_user_ids)!=1:
        return
    owner, = settings.telegram_allowed_user_ids
    revision = installed_revision()

    def guard():
        return (_enabled(store) and installed_revision()==revision and dev_engine.permitted(store,owner))

    for n, topic in enumerate(TOPICS):
        if not guard():
            return
        try:
            state = _develop(store,topic,owner,guard)
        except Exception as error:
            LOG.warning("SelfBuild v1 sha=%s area=%d status=blocked type=%s",
                        revision,n,type(error).__name__)
            continue
        if state not in ("active","retained"):
            LOG.info("SelfBuild v1 sha=%s area=%d status=%s",revision,n,state)


    if guard():
        _audit(store,settings,owner,revision)


def _audit(store,settings,owner,revision):
    """Aggregate eligibility, never project, contact, offer text or financial data."""
    from . import sales
    now = datetime.now(timezone.utc)
    window = int(now.timestamp()) // 21600
    key = "self-build:last-audit:v1"
    old = _read(store,key)
    active = {t:p for t in TOPICS if (p := active_program(store,t)) is not None}
    mark = [revision,window,len(active)]
    if mark == old:
        return
    snapshot = store.sales_snapshot(owner)
    current = (snapshot.get("day")==now.date().isoformat() and snapshot.get("version")==sales.VERSION)
    drafts = {d["signature"] for d in snapshot.get("offers",[])} if current else set()
    count = eligible = 0
    if drafts:
        for number,row in sales.candidates(store,settings,owner,now,snapshot["samples"]):
            if sales.signature(number,row) not in drafts:
                continue
            count += 1
            topic = row["topics"][0]
            if topic in active and rules.criterion(topic,active[topic],row.get("probe"),False):
                eligible += 1
    if _enabled(store) and _save(store,key,old,mark):
        LOG.info("SelfBuildAudit v1 sha=%s programs=%d total=%d live_drafts=%d matching=%d",
                 revision,len(active),len(TOPICS),count,eligible)


def wake(store, settings):
    """Only one worker per process. Durable claims also survive restarts."""
    if not _enabled(store) or not _LOCK.acquire(blocking=False):
        return

    def run():
        try:
            cycle(store,settings)
        except Exception as error:
            LOG.warning("SelfBuild v1 status=blocked type=%s",type(error).__name__)
        finally:
            _LOCK.release()

    try:
        threading.Thread(target=run,name="offer-programs",daemon=True).start()
    except Exception:
        _LOCK.release()
        raise
