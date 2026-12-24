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

from . import build_models, dev_engine, offer_rules as rules, owner_plan, processes, senior
from .director_core import installed_revision

TOPICS = ("CRM", "Таблицы")
LOG = logging.getLogger("skynet")
_LOCK = threading.Lock()
_API = threading.Lock()
# Only these two previously active, locally synthesized programs can be retained.
_PREVIOUS = "44623f05a572b916a4526b142635e9b506d83fee"
_PROBES = {3:"email", 12:"amount", 2:"generic", 8:"generic"}
_RETRY = {"budget":3600, "off":3600, "rate":1800, "deferred":300, "provider":900,
          "auth":21600, "quota":21600, "parameters":21600, "model":21600}


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",",":")).encode()).hexdigest()


def _key(topic, revision=None):
    return "self-build:v1:" + _digest([revision or installed_revision(), rules.specification(topic)])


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


def _epoch():
    # A redeploy may repair a rejected credential. Never derive an ID from its bytes.
    return _digest([os.getenv("RAILWAY_DEPLOYMENT_ID",""), bool(os.getenv("SKYNET_AUDIT_KEY"))])


def _attempt(store, task, role, packet, guard):
    if role not in ("lead", "review", "dispatch"):
        return "invalid", None
    if not _API.acquire(blocking=False):
        return "busy", None
    try:
        return _claimed(store, task, role, packet, guard)
    finally:
        _API.release()


def _claimed(store, task, role, packet, guard):
    """Persist intent before network. Uncertain or invalid outcomes never auto-retry."""
    if not guard():
        return "stopped", None
    key = task + ":" + role
    old = _read(store, key)
    fingerprint = _digest(packet)
    epoch = _epoch()
    attempts = 0
    if old is not None:
        if old["input"] != fingerprint:
            return "changed", None
        code = old["code"]
        repaired = code in ("auth","off","model","parameters") and old.get("epoch") != epoch
        if not repaired:
            attempts = old["attempt"]
            if code not in _RETRY or time.time() < old["after"] or (
                    attempts >= 3 and code not in ("budget","off","quota","deferred")):
                return code, old.get("value")
    circuit = "self-build:astra:" + installed_revision() + ":" + epoch
    failure = _read(store,circuit)
    if failure in ("auth","model","parameters"):
        processes.audit_status(failure)
        return failure, None
    if not guard():
        return "stopped", None
    claim = dict(input=fingerprint, code="uncertain", attempt=attempts+1, epoch=epoch)
    if not _save(store,key,old,claim):
        return "busy", None
    try:
        code, value = build_models.call(store,role,packet,guard)
    except Exception:
        LOG.warning("SelfBuild v1 role=%s status=uncertain", role)
        return "uncertain", None
    if code in ("auth","model","parameters"):
        _save(store,circuit,None,code)
    result = dict(claim, code=code, after=int(time.time())+_RETRY.get(code,0),
                  value=value if code=="done" else None)
    if not _save(store,key,claim,result) or not guard():
        return "stopped", None
    return code, result["value"]


def direct(store, owner, revision, plan, options, proof, guard):
    """One Astra order per distinct set of eligible local checks. Proofs stay local."""
    from .portfolio import LABELS

    def current():
        return (_enabled(store) and installed_revision()==revision and owner_plan.current() is plan
                and dev_engine.permitted(store,owner) and guard())

    if (not options or len(options)!=len(proof) or len(options)>len(LABELS)
            or any(type(k) is not str or k not in LABELS for k in options)
            or len(set(options))!=len(options) or not current()):
        return None
    task = "astra-plan:v1:" + _digest([owner,revision,options,proof])
    state, order = _attempt(store,task,"dispatch",dict(options=options),current)
    if (state!="done" or type(order) is not dict or set(order)!={"command"}
            or order["command"] not in options or not current()):
        return None
    LOG.info("AstraPlan v1 sha=%s command=%s eligible=%d",revision,order["command"],len(options))
    return order["command"]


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


def _compile(topic, order):
    if (type(order) is not dict or set(order)!={"command","probe"} or
            type(order["probe"]) is not int or order["probe"] not in _PROBES):
        raise ValueError("Invalid Astra order")
    if order["command"]=="priority":
        good = rules.synthesize(topic)
    elif order["command"]=="examples":
        good = [[m,15^m,label] for m,label in rules.cases(topic) if label!="generic"]
    else:
        raise ValueError("No compiler selected")
    # One controlled difference, independent of the order of the labels.
    mask = order["probe"]
    bad = [[mask,15^mask,_PROBES[mask]]] + [r for r in good if r[:2]!=[mask,15^mask]]
    if rules.evaluate(topic,good)!=16 or rules.evaluate(topic,bad)!=15:
        raise ValueError("Invalid control")
    return good,bad


def _active(store, topic):
    key = _key(topic)
    rec = _read(store,key)
    if rec is None:
        key = _key(topic,_PREVIOUS)
        rec = _read(store,key)
        if not rec or rec["author"]!="local" or rec["reviewer"]!="flash":
            return None
        pair, verdict = rec["pair"], rec["verdict"]
        seal = _digest([key,rec["owner"],pair,verdict,"local","flash"])
        good = rules.synthesize(topic)
    else:
        pair, verdict, order = rec["pair"], rec["verdict"], rec["order"]
        seal = _digest([key,rec["owner"],pair,verdict,order,senior.MODEL])
        good,bad = _compile(topic,order)
        if (rec["reviewer"]!=senior.MODEL or rec["author"]!="local"
                or verdict["witness"]!=order["probe"] or pair not in (dict(a=good,b=bad),dict(a=bad,b=good))):
            return None
    if (rec["seal"]!=seal or not dev_engine.permitted(store,rec["owner"])
            or not _verified(topic,pair,verdict) or pair[verdict["choice"]]!=good):
        return None
    return rules.validate(topic,good)


def active_program(store, topic):
    """Previous release is read-only. Never import its commands or test bank."""
    if topic not in TOPICS or not _enabled(store) or not owner_plan.director_ready():
        return None
    try:
        return _active(store,topic)
    except (KeyError,ValueError,TypeError):
        return None


def _develop(store, topic, owner, guard):
    key = _key(topic)
    if _read(store,key) is not None:
        return "retained" if active_program(store,topic) is not None else "recheck"
    spec = rules.specification(topic)
    status, order = _attempt(store,key,"lead",dict(spec=spec),guard)
    if status != "done":
        return "lead_" + status
    if not guard() or order["command"]=="hold":
        return "held"
    good,bad = _compile(topic,order)
    split = key + ":shuffle"
    if _read(store,split) is None:
        _save(store,split,None,secrets.randbelow(2))
    a,b = (good,bad) if _read(store,split) else (bad,good)
    pair = dict(a=a,b=b)
    # Fresh context gets only a synthetic observation and two anonymous findings.
    status, verdict = _attempt(store,key,"review",dict(spec=spec, **pair),guard)
    if status!="done":
        return "review_" + status
    if (not guard() or not _verified(topic,pair,verdict) or verdict["witness"]!=order["probe"]):
        return "disagreement"
    from .offer_samples import compile_sample
    if not compile_sample(topic,good,order["probe"])["rows"]:
        return "no_sample"
    receipt = dict(owner=owner, pair=pair, verdict=verdict, order=order, author="local",
                   reviewer=senior.MODEL, seal=_digest([key,owner,pair,verdict,order,senior.MODEL]))
    with store._db_lock:
        if not guard() or not _save(store,key,None,receipt):
            return "stopped"
    if active_program(store,topic)!=good:
        return "recheck"
    LOG.info("SelfBuild v1 sha=%s area=%d status=active lead=%s command=%s author=local "
             "reviewer=%s passed=16 control=15 witness=%d program=%s", installed_revision(),
             TOPICS.index(topic),senior.MODEL,order["command"],senior.MODEL,order["probe"],_digest(good)[:16])
    return "active"


def cycle(store, settings):
    if not _enabled(store) or not settings.telegram_ready or len(settings.telegram_allowed_user_ids)!=1:
        return
    owner, = settings.telegram_allowed_user_ids
    revision = installed_revision()
    plan = owner_plan.current()

    def guard():
        return (_enabled(store) and installed_revision()==revision and plan is not None and owner_plan.current() is plan
                and dev_engine.permitted(store,owner))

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
            LOG.info("SelfBuild v1 sha=%s area=%d status=%s previous=%s",revision,n,state,
                     active_program(store,topic) is not None)


    if guard():
        _audit(store,settings,owner,revision)


def _expand(store,topic,program,demand,window,owner):
    """Prefer new live needs, then build one missing regression every six hours.

    Same set of flags always maps to the same synthetic test. Persist no source,
    owner, contract, message or observation history in the test bank.
    """
    from .offer_samples import compile_sample
    key = _key(topic)+":samples"
    receipt = _read(store,_key(topic))
    if not receipt or receipt.get("owner")!=owner or active_program(store,topic)!=program:
        return
    old = _read(store,key)
    bank = dict(old["tests"]) if old else {}
    last = old["window"] if old else None
    # Only combinations possible in work_probe.signals, without orphan bits.
    order = dict.fromkeys([receipt["order"]["probe"],3,12,2,8,10,11,14,15])
    available = [m for m in order if str(m) not in bank]
    selected = [m for m in available if m in demand]
    if last != window:
        selected.extend([m for m in available if m not in demand][:1])
    if not selected:
        return
    for m in selected:
        sample = compile_sample(topic,program,m)
        if not sample["rows"]:
            raise ValueError("Missing test")
        bank[str(m)] = sample
    if (_enabled(store) and dev_engine.permitted(store,owner)
            and _save(store,key,old,dict(window=window,tests=bank))):
        LOG.info("SelfBuildTests v1 area=%d created=%d total=%d",
                 TOPICS.index(topic),len(selected),len(bank))


def _audit(store,settings,owner,revision):
    """Aggregate eligibility, never project, contact, offer text or financial data."""
    from . import sales
    now = datetime.now(timezone.utc)
    window = int(now.timestamp()) // 21600
    key = "self-build:last-audit:v1"
    old = _read(store,key)
    active = {t:p for t in TOPICS if (p := active_program(store,t)) is not None}
    snapshot = store.sales_snapshot(owner)
    current = (snapshot.get("day")==now.date().isoformat() and snapshot.get("version")==sales.VERSION)
    drafts = {d["signature"] for d in snapshot.get("offers",[])} if current else set()
    count = eligible = 0
    masks = {t:set() for t in active}
    if drafts:
        for number,row in sales.candidates(store,settings,owner,now,snapshot["samples"]):
            if sales.signature(number,row) not in drafts:
                continue
            count += 1
            topic = row["topics"][0]
            if topic in active and rules.criterion(topic,active[topic],row.get("probe"),False):
                masks[topic].add(sum(rules.BITS[k] for k in row["probe"]))
                eligible += 1
    for topic,program in active.items():
        if not _enabled(store) or not dev_engine.permitted(store,owner):
            return
        _expand(store,topic,program,masks[topic],window,owner)
    # Sources and sales settle after startup. Only deduplicate equal counts.
    mark = [revision,window,len(active),count,eligible]
    if mark != old and _enabled(store) and _save(store,key,old,mark):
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
