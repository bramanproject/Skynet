"""Local, bounded checks. In self-build mode Astra chooses one eligible operation."""
from datetime import datetime, timezone
from random import Random
import logging
import os

from . import agenda, bench, council, desk_loop, ideas, market, mission, owner_plan, processes, sales, skill_lab

LOG = logging.getLogger("skynet")
KEY = "portfolio:v1:"
LABELS = {
    "dispatch": "Повторный выбор порядка выполнения",
    "prospects": "Проверка предложений по свежим проектам",
    "delivery": "Испытание услуг на учебных данных",
    "cadence": "Проверка установленного детектора дрейфа",
}
SECTIONS = {"dispatch": "engineer", "prospects": "sales", "delivery": "desk", "cadence": "lipsync"}


def select(plan):
    """A task may request several local checks. No command, URL or text is interpreted."""
    known = {t["id"]: t for t in owner_plan.visible_tasks(plan)}
    priorities = plan.get("priorities", {})
    chosen = {}
    for task in owner_plan.ordered(plan):
        if task["source"] != "chat" or task["status"] != "doing":
            continue
        if "after" in task:
            parent = task["after"]
            if not isinstance(parent,str) or known.get(parent,{}).get("status") != "done":
                continue
        requested = task.get("local_checks", [])
        if not isinstance(requested,list) or len(requested)>len(LABELS):
            continue
        for kind in requested:
            if isinstance(kind,str) and kind in LABELS:
                chosen.setdefault(kind,[]).append(task)
    def rank(kind):
        level = priorities.get(SECTIONS[kind], "system")
        return agenda.LEVELS.index(level) if level in agenda.LEVELS else len(agenda.LEVELS)
    return {kind:chosen[kind] for kind in sorted(chosen,key=rank)}


def challenge(seed):
    """A new daily holdout, disjoint from the original council datasets.
    Choose forecast as the predeclared challenger, never tune on these losses.
    """
    tests = 0
    baseline, candidate = [0,0], [0,0]
    passed = True
    for batch in range(3):
        rng = Random(seed * 3 + batch)
        before, after = [0,0], [0,0]
        for i in range(64):
            size = rng.randint(9,21)
            slots = 2 + i % 5
            graph = {j:tuple(k for k in range(j) if rng.random()<.10) for j in range(size)}
            actual = {j:rng.choice((1,2,3,7,20,45)) for j in graph}
            estimate = {j:max(1,round(v*rng.uniform(.75,1.25))) for j,v in actual.items()}
            rule = bench.forecast(graph,estimate,slots)
            for metrics,policy in ((before,"FIFO"),(after,rule)):
                total, completion = bench.simulate(graph,actual,slots,policy,estimates=estimate)
                metrics[0] += total
                metrics[1] += completion
            tests += 1
        passed &= after[0] <= before[0] and after[1] < before[1]
        for k in (0,1):
            baseline[k] += before[k]
            candidate[k] += after[k]
    for risk in bench.RISKS[bench.QUEUE]:
        stress = council.stress(bench.QUEUE,risk,"forecast")
        passed &= stress["passTest"]
        tests += 1
    return dict(checks=tests, before=baseline, after=candidate,
                decision="forecast" if passed else "FIFO")


def clock():
    return datetime.now(timezone.utc)


def observe(kind,store,settings,owner,now):
    day = now.date().isoformat()
    if kind == "dispatch":
        evidence = council.snapshot(store,bench.QUEUE)
        if evidence.get("phase") != "complete":
            return None
        return [day,council.VERSION,evidence.get("decision"),evidence.get("result")]
    if kind == "prospects":
        if not market.enabled(settings):
            return None
        # Health is monitored separately. Only the exact set of eligible
        # drafts can change this test's outcome (or the day for the fixture).
        if any(state.get("status")=="running" and 0<=int(now.timestamp())-state.get("attempt",0)<300
               for f in market.enabled(settings) if f in ideas.PROJECT_FEEDS
               for state in [store.market_state(f)]):
            return None
        current = desk_loop.projects(store,settings,owner,now)
        return [day, mission.plan_version(current).hex()]
    if kind == "delivery":
        return [day, sales.VERSION]
    if kind == "cadence":
        return [day,council.VERSION]
    raise ValueError


def work(kind,store,settings,owner,now,expected=None):
    seed = now.date().toordinal()
    from . import frontier
    if kind == "dispatch":
        result=challenge(seed)
        study=frontier.batches(seed)
        if study["regressed"]:
            result["decision"]="FIFO"
        return dict(result,study=study)
    if kind == "prospects":
        current = desk_loop.projects(store,settings,owner,now)
        if expected is not None and mission.plan_version(current).hex()!=expected:
            return None
        if current:
            valid = 0
            for number,row,offer in current.values():
                topic = row["topics"][0]
                valid += (offer == sales.prepare(number,row,sales.sample(topic))
                          and desk_loop.check_draft(topic,offer))
            return dict(checks=len(current), verified=valid,
                        decision="prepared" if valid==len(current) else "hold")
        # No live project. Exercise isolation across failed feeds locally.
        comparison = skill_lab.compare(seed)
        return dict(checks=comparison["candidate"]["total"],verified=0,
                    decision="no_project" if comparison["passed"] else "hold")
    if kind == "delivery":
        verified = 0
        for topic in sales.PITCH:
            sample = sales.sample(topic)
            for language in ("101","d101"):
                offer = sales.prepare(language,dict(topics=[topic]),sample)
                if not desk_loop.check_example(topic,offer) or not desk_loop.check_draft(topic,offer):
                    return dict(checks=verified,decision="hold")
                verified += 1
        return dict(checks=verified,decision="synthetic")
    if kind == "cadence":
        from pilots.drift_detector import inspect_markers
        rng = Random(seed)
        checks = errors = 0
        for rate in (24,25,30,60,120,24000/1001,30000/1001,60000/1001):
            for n in (11,19,29):
                speech = [250*i + rng.randint(-20,20) for i in range(1,n+1)]
                for sign in (-1,1):
                    for progressive in (False,True):
                        motion = [round(t+(1+sign*progressive*(t-speech[0])/(speech[-1]-speech[0]))*1000/rate)
                                  for t in speech]
                        motion[rng.randrange(n)] += 1000/rate
                        result = inspect_markers(speech,motion,rate)
                        errors += result["progressive"] != progressive
                        checks += 1
        return dict(checks=checks, errors=errors,decision="hold" if errors else "synthetic",
                    study=frontier.markers(seed))
    raise ValueError


def stamp(kind, tasks, revision, inputs):
    return mission.plan_version([kind,tasks,revision,inputs]).hex()


def _pending(store, settings, owner, revision, plan, guard, status):
    """Keep proof data and task contents local. The ordered ids are the command vocabulary."""
    from .autonomy import read
    pending = {}
    for kind,tasks in select(plan).items():
        if not guard():
            return {}
        status[kind] = "waiting"
        key = KEY+kind
        try:
            now = clock()
            previous = read(store,key)
            inputs = observe(kind,store,settings,owner,now)
            if inputs is None:
                continue
            identity = stamp(kind,tasks,revision,inputs)
            if previous.get("stamp")==identity:
                status[kind] = identity
                continue
            pending[kind] = identity, inputs, now, previous
        except Exception as exc:
            status[kind] = "error"
            LOG.warning("Portfolio observation deferred kind=%s type=%s",kind,type(exc).__name__)
    return pending


def _directed():
    return os.getenv("RAILWAY_GIT_BRANCH") == "main" and os.getenv("SKYNET_SELF_BUILD") == "v1"


def cycle(store, settings, owner, revision, plan, guard):
    """Recompute only changed inputs. Keep one current proof and the preceding decision per skill."""
    from .autonomy import read, save
    status = {}
    directed = _directed()
    pending = _pending(store, settings, owner, revision, plan, guard, status)
    if directed and pending:
        from . import self_build
        options = list(pending)
        proof = [pending[k][0] for k in options]
        if not guard():
            return {}
        try:
            command = self_build.direct(store, owner, revision, plan, options, proof, guard)
        except Exception as exc:
            LOG.warning("Portfolio command deferred type=%s",type(exc).__name__)
            return status
        if type(command) is not str or command not in pending:
            return status
        # A completed step, changed order or stale observation invalidates this choice.
        current = _pending(store, settings, owner, revision, plan, guard, status)
        if list(current) != options or [row[0] for row in current.values()] != proof:
            return status
        pending = {command: current[command]}

    for kind,(identity,inputs,now,previous) in pending.items():
        if not guard() or directed != _directed():
            return {}
        key = KEY+kind
        try:
            with processes.track(kind) as event:
                args=(inputs[1],) if kind=="prospects" else ()
                result = work(kind,store,settings,owner,now,*args)
                if result is None:
                    event["status"]="deferred"
                    continue
                event["checks"] = result["checks"]
                with store._db_lock, store.db:
                    store.db.execute("BEGIN IMMEDIATE")
                    if (not guard() or directed != _directed()
                            or inputs != observe(kind,store,settings,owner,clock())
                            or identity != stamp(kind,select(plan).get(kind),revision,inputs)
                            or previous.get("stamp") != read(store,key).get("stamp")):
                        event["status"]="deferred"
                        continue
                    if result["decision"]=="hold":
                        event["status"]="blocked"
                    save(store,key,stamp=identity,revision=revision,at=processes.now(),day=inputs[0],
                         previous=previous.get("decision"),**result)
                    status[kind] = identity
                if result.get("study"):
                    LOG.info("PlanStudy v1 kind=%s stats=%s",kind,result["study"])
                LOG.info("Portfolio v1 kind=%s decision=%s checks=%d before=%s after=%s verified=%d",
                         kind,result["decision"],result["checks"],result.get("before","-"),
                         result.get("after","-"),result.get("verified",0))
        except Exception as exc:
            status[kind] = "error"
            LOG.warning("Portfolio deferred kind=%s type=%s",kind,type(exc).__name__)
    return status


def use_forecast(store,revision,plan):
    from .autonomy import read
    tasks=select(plan).get("dispatch")
    if not tasks:
        return False
    proof=read(store,KEY+"dispatch")
    inputs=observe("dispatch",store,None,None,clock())
    return bool(inputs and proof.get("decision")=="forecast"
                and proof.get("stamp")==stamp("dispatch",tasks,revision,inputs))


def steps(store,revision,plan,status):
    from .autonomy import read
    rows=[]
    for kind in select(plan):
        proof=read(store,KEY+kind)
        current=(proof.get("revision")==revision and proof.get("day")==clock().date().isoformat()
                 and proof.get("stamp")==status.get(kind))
        decision=proof.get("decision") if current else "hold" if status.get(kind)=="error" else None
        names={"FIFO":"сохранён исходный порядок","forecast":"прогноз прошёл контроль",
               "no_project":"готовых разовых предложений нет","prepared":"проверены частные черновики",
               "synthetic":"учебные данные","hold":"контроль не пройден"}
        rows.append(dict(code=kind,section=SECTIONS[kind],label=LABELS[kind]+" · "+names.get(decision,"ожидание данных"),
                         checks=proof["checks"] if current else 0,at=proof.get("at") if current else None,
                         state="blocked" if decision=="hold" else "done" if current else "new",
                         detail="hold" if decision=="hold" else ""))
    return rows
