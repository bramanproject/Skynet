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


_DENIED = ("off", "auth", "model", "parameters", "quota", "budget")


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
    circuit = "self-build:unavailable:" + installed_revision() + (
        ":gpt" if role in ("review","design") else ":flash")
    failure = _read(store,circuit)
    if failure in ("auth","model","parameters"):
        return failure, None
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
    if code in ("auth","model","parameters"):
        _save(store,circuit,None,code)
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


def _matrix(topic, pair):
    """Independent finite reference for locally generated templates only.

    In increasing input-mask order (bit 0 is duplicate). A program cannot
    authorize any communication or run Python. Not a remote model review.
    """
    reference = {"CRM": "ggedggedaaedmmed",
                 "Таблицы": "ggedggedaaaammmm"}[topic]
    labels = {"g":"generic","e":"email","d":"duplicate","a":"amount","m":"missing"}
    mismatches = {k: [m for m,c in enumerate(reference)
                      if rules.dispatch(topic,program,m) != labels[c]]
                  for k,program in pair.items()}
    winners = [k for k,errors in mismatches.items() if not errors]
    if len(winners)!=1 or pair[winners[0]]!=rules.synthesize(topic):
        raise ValueError("Unverified local program")
    other = "b" if winners[0]=="a" else "a"
    return dict(choice=winners[0],witness=mismatches[other][0])


def active_program(store, topic):
    """Revalidate the stored proof and every input before use. No network."""
    if topic not in TOPICS or not _enabled(store) or not owner_plan.director_ready():
        return None
    key = _key(topic)
    receipt = _read(store,key)
    if not receipt or not dev_engine.permitted(store,receipt["owner"]):
        return None
    pair, verdict = receipt["pair"], receipt["verdict"]
    author, reviewer = receipt["author"], receipt["reviewer"]
    if (reviewer not in ("gpt","flash","matrix") or author not in ("flash","local")
            or author=="flash" and reviewer!="gpt"
            or receipt["seal"] != _digest([key, receipt["owner"], pair, verdict, author, reviewer])
            or not _verified(topic,pair,verdict)):
        return None
    if reviewer=="matrix" and _matrix(topic,pair)!=verdict:
        return None
    return rules.validate(topic,pair[verdict["choice"]])


def _develop(store, topic, owner, guard):
    key = _key(topic)
    if _read(store,key) is not None:
        return "retained" if active_program(store,topic) is not None else "recheck"
    spec = rules.specification(topic)
    status, design = _attempt(store,key,"design",dict(spec=spec),guard)
    local = status in _DENIED
    if local:
        draft = []
    else:
        if status != "done":
            return "design_" + status
        status, answer = _attempt(store,key,"build",dict(spec=spec, focus=design["focus"]),guard)
        if status not in ("done", "invalid", *_DENIED):
            return "build_" + status
        draft = answer["rules"] if status=="done" else []
    score = rules.evaluate(topic,draft)
    author = "flash" if score==16 else "local"
    if score < 16:
        # Generate from the acceptance matrix, never silently pass a wrong draft.
        good = rules.synthesize(topic)
        if local:
            # Mutate only one well-formed case, with a plausible alternative.
            # Both programs must agree on the remaining 15 inputs.
            mask, wrong = (3,"email") if topic=="CRM" else (12,"amount")
            bad = [[mask,15 ^ mask,wrong]] + good
        else:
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
    # The provider that proposed a rule cannot review it. No fallback after
    # disagreement, an invalid answer, interruption, or an uncertain charge.
    reviewer = "flash" if local else "gpt"
    status, verdict = _attempt(store,key,"flash_review" if local else "review",
                               dict(spec=spec, **pair),guard)
    if local and status in _DENIED:
        reviewer = "matrix"
        verdict = _matrix(topic,pair)
    elif status != "done":
        return "review_" + status
    if not _verified(topic,pair,verdict):
        return "disagreement"
    # Exercise a real parser on synthetic rows before allowing the rule into a draft.
    from .offer_samples import compile_sample
    witness = verdict["witness"]
    # A false positive on a generic input has no CSV finding of its own.
    # The witness was already checked against both programs by _verified.
    probe = witness if rules.dispatch(topic,good,witness)!="generic" else 3
    example = compile_sample(topic,good,probe)
    if not example["rows"]:
        return "no_sample"
    receipt = dict(owner=owner, pair=pair, verdict=verdict, author=author,
                   reviewer=reviewer, seal=_digest([key,owner,pair,verdict,author,reviewer]))
    with store._db_lock:
        if not guard() or not _save(store,key,None,receipt):
            return "stopped"
    loaded = active_program(store,topic)
    if loaded != good:
        return "recheck"
    LOG.info("SelfBuild v1 sha=%s area=%d status=active author=%s reviewer=%s baseline=%d draft=%d passed=16 "
             "control=%d witness=%d program=%s", installed_revision(), TOPICS.index(topic),author,reviewer,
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


def _expand(store,topic,program,demand,window,owner):
    """Prefer new live needs, then build one missing regression every six hours.

    Same set of flags always maps to the same synthetic test. Persist no source,
    owner, contract, message or observation history in the test bank.
    """
    from .offer_samples import compile_sample
    key = _key(topic)+":samples"
    old = _read(store,key)
    bank = dict(old["tests"]) if old else {}
    last = old["window"] if old else None
    # Only combinations possible in work_probe.signals, without orphan bits.
    available = [m for m in (3,12,2,8,10,11,14,15) if str(m) not in bank]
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
