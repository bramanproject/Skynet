"""Bounded local actions selected from the reviewed audit. No models or external I/O."""
from datetime import datetime, timezone
import json
import logging
from . import audit, goal_planner, market, mission, opportunity_book, processes, sales, owner_plan

LOG = logging.getLogger("skynet")
KEY = "audit-work:v1:"
TOPICS = dict(zip(("crm","tables","api","bot"),("CRM","Таблицы","API","Telegram-бот")))
CHECKS = {"exports":"Сверить две таблицы и исправить расчёт по количеству",
          "capabilities":"Найти недостающий способ проверки CRM и подготовить задание",
          "book":"Объединить карточки и сохранить источники",
          "reconcile":"Сверить уникальность и статусы источников",
          **{"demo-"+k:"Проверить пример услуги · "+v for k,v in TOPICS.items()},
          **{"match-"+k:"Сопоставить заказ и проверенную услугу · "+v for k,v in TOPICS.items()}}
GRAPH = {"exports":(), "capabilities":(), "book":(), "reconcile":("book",)}
for code in TOPICS:
    GRAPH["demo-"+code] = ()
    GRAPH["match-"+code] = ("reconcile","demo-"+code)


def clock():
    return datetime.now(timezone.utc)


def objectives(snapshot, priority):
    goals = [goal_planner.Goal("reconcile",priority,15),goal_planner.Goal("capabilities",priority,2)]
    goals.append(goal_planner.Goal("exports",priority,3))
    for code,topic in TOPICS.items():
        n = sum(r["state"]=="candidate" and r["topic"]==topic for r in snapshot["records"])
        # A fresh opportunity adds urgency. No matches still leaves service validation useful.
        goals.append(goal_planner.Goal(("match-" if n else "demo-")+code,priority,4,min(30,n*10)))
    return goals


def perform(action, inputs, parents):
    if action=="exports":
        from .export_check import verify
        return verify()
    if action=="capabilities":
        from .capability_gap import review
        return review()
    if action=="book":
        return inputs
    if action=="reconcile":
        book = parents["book"]
        rows = book["records"]
        if len({r["key"] for r in rows})!=len(rows):
            raise ValueError("Duplicate opportunity")
        counts = dict(candidate=0,rejected=0,inactive=0,conflict=0)
        matches = {t:[] for t in TOPICS.values()}
        duplicates = 0
        for row in rows:
            counts[row["state"]] += 1
            duplicates += len(row["sources"])-1
            if row["state"]=="candidate":
                if "fresh" not in row["sources"].values():
                    raise ValueError("No current evidence")
                matches[row["topic"]].append(row["key"])
        return dict(counts=counts,duplicates=duplicates,matches=matches)
    kind,code = action.split("-")
    topic=TOPICS[code]
    if kind=="demo":
        # sample runs a local implementation against an independent known answer.
        example=sales.sample(topic)
        if not isinstance(example,str) or not example.strip():
            raise ValueError("Empty example")
        return {"topic":topic,"sample":mission.plan_version(example).hex()}
    if kind=="match":
        demo=parents["demo-"+code]
        if demo["topic"] != topic or not demo["sample"]:
            raise ValueError("Unverified service")
        return {"matches":parents["reconcile"]["matches"][topic]}
    raise ValueError("Unsupported action")


def _load(store,key):
    row=store.db.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
    return json.loads(row[0]) if row else {}


def _inputs(store,settings,owner):
    feeds={k:store.market_state(k) for k in market.enabled(settings)}
    return opportunity_book.project(feeds,owner,clock())


def _summary(order,receipts):
    result=receipts.get("reconcile",{}).get("output",{})
    counts=result.get("counts",{})
    blocked=[action for action in order if receipts.get(action,{}).get("state")=="blocked"]
    held=set(blocked)
    for action,deps in order.items():
        if held.intersection(deps):
            held.add(action)
    health=receipts.get("book",{}).get("output",{}).get("health",{})
    skills=receipts.get("capabilities",{}).get("output",{})
    return dict(gaps=[v for v in skills.values() if v["state"]=="gap"],
                adapters=sum(v["state"]=="available" for v in skills.values()),
                fresh=sum(v=="fresh" for v in health.values()),sources=len(health),
                unique=sum(counts.values()) if result else None,
                candidates=counts.get("candidate"), duplicates=result.get("duplicates"),
                rejected=counts.get("rejected"),conflicts=counts.get("conflict"),
                invalid=receipts.get("book",{}).get("output",{}).get("invalid"),
                services=sum(k.startswith("demo-") and v["state"]=="done" for k,v in receipts.items()),
                ready=sum(len(v["output"]["matches"]) for k,v in receipts.items()
                          if k.startswith("match-") and v["state"]=="done"),
                total=len(order),done=len(receipts)-len(blocked),blocked=blocked,
                held=len(held)-len(blocked),remaining=len(set(order)-held-receipts.keys()),
                actions=[dict(label=CHECKS[k],status=receipts[k]["state"] if k in receipts
                              else "held" if k in held else "new") for k in order])


def cycle(store, settings, owner, revision, plan, *, limit=12):
    """Reuse exact proofs only. Commit one local action at a time after a fresh guard."""
    from . import autonomy
    if (not settings or type(owner) is not int or
            set(getattr(settings,"telegram_allowed_user_ids",()))!={owner}):
        return {}
    def active():
        root=autonomy.active(store,owner,revision).get(audit.ROOT,{})
        return (root.get("audit")==audit.PLAN["version"] and
                owner_plan.current() is plan and root.get("priority")=="direct")
    if not active():
        return {}
    key=KEY+str(owner)
    with store._db_lock:
        snap=_inputs(store,settings,owner)
        previous=_load(store,key)
    goals=objectives(snap,owner_plan.RANK["direct"])
    order=goal_planner.expand(goals,GRAPH)
    receipts={}
    stamps={}
    for name,deps in order.items():
        fingerprint=[audit.PLAN["version"],revision,name,[stamps[k] for k in deps]]
        if name=="book":
            fingerprint.append(snap)
        if name.startswith("demo-"):
            fingerprint.append(sales.VERSION)
        stamps[name]=mission.plan_version(fingerprint).hex()
        saved=previous.get(name,{})
        if (saved.get("stamp")==stamps[name] and saved.get("state") in ("done","blocked")
                and all(receipts.get(d,{}).get("state")=="done" for d in deps)):
            receipts[name]=saved
    for _ in range(min(limit,len(order))):
        if not active():
            return {}
        action=goal_planner.choose(goals,order,{k:v["state"] for k,v in receipts.items()},
                                   {"book":2,**{"demo-"+k:3 for k in TOPICS}})
        if action is None:
            break
        with processes.track("audit_local") as event:
            try:
                output=perform(action,snap,{k:receipts[k]["output"] for k in order[action]})
                proof=dict(state="done",output=output,stamp=stamps[action])
            except (ValueError,TypeError,KeyError,RuntimeError,ArithmeticError,ImportError,OSError) as exc:
                proof=dict(state="blocked",reason=type(exc).__name__,stamp=stamps[action])
                event["status"]="blocked"
            with store._db_lock, store.db:
                store.db.execute("BEGIN IMMEDIATE")
                if not active() or previous!=_load(store,key) or snap!=_inputs(store,settings,owner):
                    event["status"]="deferred"
                    return {}
                receipts[action]=proof
                store.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                                 (key,json.dumps(receipts,separators=(",",":"))))
                previous=receipts.copy()
            event["checks"]=1
            LOG.info("AuditWork v1 sha=%s operation=%s state=%s",revision[:12],action,proof["state"])
    with store._db_lock:
        if not active() or snap!=_inputs(store,settings,owner) or previous!=_load(store,key):
            return {}
    return _summary(order,receipts)
