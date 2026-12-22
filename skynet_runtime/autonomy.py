"""Bounded development graph. Plan fields select local handlers, never commands."""
import ast
from . import continuation as edits
import base64
import itertools
import json
import logging
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from . import department_briefs as briefs, director_pr as pr, mission, owner_plan, processes, senior, bench, council

LOG = logging.getLogger("skynet")
TASK = "autonomy-20261221"
BRANCH = "director/drift-detector-v1"
PATH = "pilots/drift_detector.py"
DRAFT = "engineering:drift-draft-v1"
GRAPH = {
    "matrix": (TASK, ()), "queue": (TASK, ("matrix",)),
    "isolation": ("parallel-20261221", ()), "routing": ("routes-20261221", ()),
    "identity": ("mission-20261221", ()), "classifier": ("chat-control-20261220", ()),
    "quality": ("chat-control-20261220", ()), "media": (pr.TASK, ()), "drift": (pr.TASK, ("media",)),
    "generate": (pr.TASK, ("drift",)), "publish": (pr.TASK, ("generate",)),
    "checks": (pr.TASK, ("publish",)), "handoff": (pr.TASK, ("checks",)),
}
VIEW = {"steps": [], "reason": "sync"}


def ready(graph, states, paused=False):
    if paused:
        return []
    return [name for name, deps in graph.items() if states.get(name, "new") == "new"
            and all(states.get(dep) == "done" for dep in deps)]


def vectors():
    # Independent oracle for a fork followed by a join. Cover both branches,
    # recovered work, partial failure and stop, with no user data in the test.
    graph = {0: (), 1: (), 2: (0, 1)}
    states = ("new", "running", "done", "blocked", "retry")
    rows = []
    for a,b,c,pause in itertools.product(range(5), range(5), range(5), range(2)):
        expected = [] if pause else ([0]*(a==0) + [1]*(b==0) + [2]*(a==b==2 and c==0))
        actual = ready(graph, {0:states[a], 1:states[b], 2:states[c]}, pause)
        if actual != expected:
            raise ValueError("dispatch regression")
        rows.append((a,b,c,pause,sum(1<<i for i in expected)))
    return rows


def generate():
    # Fixed, inert source only. No model strings, uploaded data or shell.
    module="""from skynet_runtime.bench import drift


def inspect_markers(speech, motion, fps, *, allow_bad_marker=False, rounded_speech=None):
    detail = {}
    change = drift(speech, motion, fps, "pairs", observation=detail,
                   allow_bad_marker=allow_bad_marker, rounded_speech=rounded_speech)
    if detail.get("ambiguous"):
        return {"drift_frames": None, "progressive": None, "needs_precision": True}
    result = {"drift_frames": change, "progressive": abs(change) > 0.5}
    if "drift_range" in detail:
        result["drift_range"] = detail["drift_range"]
    return result
"""
    test="""import unittest
from pilots.drift_detector import inspect_markers


class FractionalDrift(unittest.TestCase):
    def test_independent_series(self):
        for fps in (24000/1001, 30000/1001, 60000/1001, 120):
            for sign in (-1, 1):
                for size in (11, 19, 31):
                    speech = [250*i for i in range(1, size+1)]
                    for gradual in (True, False):
                        motion = [round(t + (1.2 + sign * i/(size-1)*gradual) * 1000/fps)
                                  for i, t in enumerate(speech)]
                        motion[1] += 1.1 * 1000/fps
                        result = inspect_markers(speech, motion, fps)
                        self.assertEqual(result["progressive"], gradual)
                        self.assertAlmostEqual(result["drift_frames"], sign*gradual, delta=.2)
"""
    ast.parse(module)
    ast.parse(test)
    return {PATH:module, "tests/test_generated_drift.py":test}


def integrated():
    """Detect the reviewed pilot in this build, never infer integration from PR status."""
    root = Path(__file__).resolve().parents[1]
    return all((root/path).is_file() and (root/path).read_bytes()==content.encode()
               for path,content in generate().items())


def read(store, key):
    with store._db_lock:
        row = store.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else {}


def save(store, key, **data):
    with store._db_lock, store.db:
        store.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, json.dumps(data)))


def tasks(plan):
    done = {t["id"] for t in owner_plan.visible_tasks(plan) if t["status"]=="done"}
    return {t["id"]: t for t in owner_plan.ordered(plan)
            if t["source"] == "chat" and t["status"] == "doing" and
            ("after" not in t or (isinstance(t["after"],str) and t["after"] in done))}


def active(store, owner, revision):
    from .dev_engine import permitted
    plan = owner_plan.current()
    if (not revision or pr.installed_revision() != revision or not permitted(store, owner)
            or getattr(plan, "cached", True) or getattr(plan, "revision", None) != revision):
        return {}
    return tasks(plan)


def proposal(store, revision, guard, *, follow=False):
    key,branch = (edits.DRAFT,edits.BRANCH) if follow else (DRAFT,BRANCH)
    def fresh():
        sha,plan = owner_plan._read()
        if (sha != revision or pr.TASK not in tasks(plan) or not guard()
                or follow and tasks(plan)[pr.TASK].get("next_trial")!="clock-edits-v1"):
            raise PermissionError
    old = read(store, key)
    if old.get("stage") == "opened":
        return "done" if old.get("base")==revision else "changed"
    if old:
        # Never replay an ambiguous write. Recover an opened PR by exact refs.
        if old.get("head") and old.get("base")==revision:
            prs = pr.github("GET", pr.ROOT+"/pulls?state=open&head="+pr._REPO.split("/")[0]+":"+branch)
            if len(prs)==1 and match(prs[0], old["head"], old["base"],branch):
                save(store,key,**dict(old,stage="opened",number=prs[0]["number"]))
                return "done"
        return "uncertain"
    evidence=council.snapshot(store,bench.SYNC)
    if (evidence.get("decision")!="tested" or evidence.get("phase")!="complete"
            or evidence["result"]["method"]!="pairs" or not bench.validate(bench.SYNC,"pairs")["accepted"]):
        return "hold"
    body = edits.generate() if follow else generate()
    if follow and (Path(__file__).resolve().parents[1]/edits.PATH).exists():
        return "changed"
    fresh()
    with store._db_lock, store.db:
        if not store.db.execute("INSERT OR IGNORE INTO settings VALUES(?,?)",
                (key,json.dumps(dict(stage="creating",base=revision)))).rowcount:
            return "uncertain"
    ref = pr.github("POST",pr.ROOT+"/git/refs",dict(ref="refs/heads/"+branch,sha=revision))
    if ref["ref"]!="refs/heads/"+branch or ref["object"]["sha"]!=revision:
        return "uncertain"
    fresh()
    change = dict(branch=dict(repositoryNameWithOwner=pr._REPO,branchName=branch),expectedHeadOid=revision,
                  message=dict(headline=edits.TITLE if follow else "Add an isolated gradual drift detector with independent fractional-rate cases"),
                  fileChanges=dict(additions=[dict(path=path,contents=base64.b64encode(source.encode()).decode()) for path,source in body.items()]))
    oid = pr.github("POST","/graphql",dict(query=pr.MUTATION,variables=dict(input=change)))["data"]["createCommitOnBranch"]["commit"]["oid"]
    if not pr.re.fullmatch("[0-9a-f]{40}",oid) or oid==revision:
        return "uncertain"
    save(store,key,stage="committed",base=revision,head=oid)
    fresh()
    draft = pr.github("POST",pr.ROOT+"/pulls",dict(base=pr._BRANCH,head=branch,draft=True,
        title=edits.TITLE if follow else "Director · distinguish gradual drift from constant lip-sync offset",
        body=edits.BODY if follow else "Isolated marker analysis and regression tests. No external media or runtime activation."))
    if not match(draft,oid,revision,branch):
        return "uncertain"
    save(store,key,stage="opened",base=revision,head=oid,number=draft["number"])
    LOG.info("ClockDraft v1 pr=%d sha=%s cases=22" if follow else "DriftDraft v1 pr=%d sha=%s cases=48",draft["number"],oid)
    return "done"


def match(draft,oid,base,branch=BRANCH):
    return (type(draft["number"]) is int and draft["number"]>0 and draft["head"]["sha"]==oid
            and draft["head"]["ref"]==branch and draft["head"]["repo"]["full_name"]==pr._REPO
            and draft["base"]["sha"]==base and draft["base"]["ref"]==pr._BRANCH)


def check_ci(draft,branch=BRANCH):
    head = draft["head"]
    info = pr.github("GET",pr.ROOT+"/pulls/"+str(draft["number"]))
    if not match(info,head,draft["base"],branch) or info["state"]!="open":
        return "changed"
    try:
        data = pr.github("GET",pr.ROOT+"/actions/runs?head_sha="+head+"&per_page=10")
    except RuntimeError as exc:
        if str(exc) not in ("http-403","http-404"):
            raise
        query = """query($oid:GitObjectID!){repository(owner:"bramanproject",name:"Skynet"){
          object(oid:$oid){... on Commit{oid statusCheckRollup{state contexts(first:30){nodes{
            ... on CheckRun{name conclusion status detailsUrl}}}}}}}}"""
        obj = pr.github("POST","/graphql",dict(query=query,variables=dict(oid=head)))["data"]["repository"]["object"]
        roll = obj.get("statusCheckRollup")
        if obj["oid"]!=head or not roll:
            return "waiting"
        if roll["state"] in ("FAILURE","ERROR"):
            return "failed"
        passed = {x.get("name") for x in roll["contexts"]["nodes"] if x.get("conclusion")=="SUCCESS"}
        return "done" if roll["state"]=="SUCCESS" and {"python-tests","container-smoke"}<=passed else "waiting"
    runs = [r for r in data["workflow_runs"] if r["head_sha"]==head and r["name"]=="tests"
            and r["path"]==".github/workflows/tests.yml" and r["head_branch"]==branch]
    if not runs or any(r["status"]!="completed" for r in runs):
        return "waiting"
    for run in runs:
        if run["conclusion"]!="success":
            return "failed"
        if type(run.get("id")) is not int:
            return "waiting"
        jobs=pr.github("GET",pr.ROOT+"/actions/runs/"+str(run["id"])+"/jobs")["jobs"]
        passed={job["name"] for job in jobs if job.get("head_sha")==head and
                job.get("status")=="completed" and job.get("conclusion")=="success"}
        if not {"python-tests","container-smoke"} <= passed:
            return "waiting"
    return "done"


def experiment(name, revision):
    if name=="controls":
        edits.generate()
        return 22
    if name=="matrix":
        return len(vectors())
    if name=="generate":
        generate()
        return 2
    if name=="routing":
        key=GRAPH[name][0]
        plan=owner_plan._Plan(dict(tasks=[dict(id=key,source="chat",priority="direct",status="doing")]),"",True)
        data=dict(revision=revision,enabled=True,briefs=[briefs.prepare((key,revision))])
        for cached,status,valid in ((True,"doing",False),(False,"doing",True),(False,"blocked",False)):
            plan.cached=cached
            plan["tasks"][0]["status"]=status
            if bool(briefs.current(data,revision,plan=plan))!=valid:
                raise ValueError
        return 3
    if name=="identity":
        sample=dict(tasks=[dict(id=TASK,source="chat",priority="direct",status="doing",title="sample")])
        stamp,facts=mission.plan_snapshot(sample)
        sample["tasks"][0]["check"]="hidden-marker"
        current,after=mission.plan_snapshot(sample)
        if stamp==current or facts!=after or "hidden-marker" in str(after):
            raise ValueError
        return 2
    if name=="isolation":
        from pathlib import Path
        from . import dev_engine
        # Compare the two independently generated files in this installation.
        tests=Path(__file__).resolve().parents[1]/"tests"
        if not (tests/"test_generated_queue_recovery.py").is_file():
            raise ValueError
        if (tests/"test_generated_sync_boundaries.py").read_text()!=dev_engine.candidate(dev_engine.media()):
            raise ValueError
        if len({pr.PATH,dev_engine.PATH,PATH})!=3 or len({pr._BRANCH,pr.BRANCH,dev_engine.BRANCH,BRANCH})!=4:
            raise ValueError
        return 4
    raise ValueError


def execute(store, owner, revision, name, task):
    from . import dev_engine
    def guard():
        return active(store,owner,revision).get(task["id"])==task
    if not guard():
        return "stale",0
    if name in bench.GOALS:
        with processes.track(name) as event:
            code,count=council.run(store,name,guard)
            event.update(status="done" if code=="done" else "blocked",checks=count)
            return code,count
    if name in ("classifier","media"):
        checks=dev_engine.run(store,owner,name,revision)
        if not checks or not guard():
            return "stale",0
        return "done",checks
    with processes.track(name) as event:
        code="done"
        follow = name in ("submit_controls","verify_controls","report_controls")
        branch = edits.BRANCH if follow else BRANCH
        key = edits.DRAFT if follow else DRAFT
        if name=="quality":
            event["checks"]=council.update_quality(store,guard)
        elif name in ("publish","submit_controls"):
            def may_write():
                return guard() and pr.write_allowed(store,owner)
            code=proposal(store,revision,may_write,follow=follow) if may_write() else "off"
        elif name in ("checks","verify_controls"):
            code=check_ci(read(store,key),branch)
        elif name in ("handoff","report_controls"):
            draft=read(store,key)
            code=check_ci(draft,branch)
            if code=="done" and guard():
                uid=("portfolio-" if follow else "drift-")+draft["head"][:24]
                subject="Липсинк · монтажные склейки" if follow else "Липсинк · проверка детектора"
                intro=("Директор составил 22 проверки частоты кадров до и после склейки."
                       if follow else "Директор подготовил детектор дрейфа и 48 контрольных сценариев.")
                body=(f"{intro} Данные синтетические. Оба задания GitHub прошли для PR №{draft['number']} "
                      f"({draft['head'][:12]}). Дальше нужна независимая проверка перед выпуском.")
                if not pr.owner_cycle.put(store,uid,"report",subject,body) or not pr.owner_cycle.receipt(store,uid):
                    code="delivery"
                else:
                    LOG.info("PlanReceipt v1 pr=%d sha=%s delivered=1",draft["number"],draft["head"])
        else:
            event["checks"]=experiment(name,revision)
        if not guard():
            code="stale"
        event["status"]={"done":"done","waiting":"deferred","stale":"deferred"}.get(code,"blocked")
        return code,event["checks"]


def checkpoint(revision,name,task):
    config=council.VERSION if name in bench.GOALS else ""
    return "graph:v2:"+name+":"+revision+":"+mission.plan_version([task,config]).hex()[:24]


def finish(store,key,name,code,count):
    # Waits are not failed attempts. Only retry reads, idempotent delivery
    # and confirmed rejections. Unconfirmed external writes stay blocked.
    previous=read(store,key)
    attempts=previous.get("attempts",0)
    streak=previous.get("streak",0)+1 if previous.get("detail")==code else 1
    delay=0
    if code in ("stale","deferred"):
        delay=min(300,5*2**min(6,streak-1))
    elif code=="waiting":
        delay=min(900,5*streak)
    elif code in ("rate","quota","budget","delivery","off"):
        delay=min(3600,(300 if code in ("quota","budget","off") else 15)*2**min(8,streak-1))
    elif code=="retry":
        attempts+=1
        if attempts<=6:
            delay=10*2**(attempts-1)
    state="retry" if delay else "done" if code=="done" else "blocked"
    save(store,key,state=state,detail=code,checks=count,attempts=attempts,streak=streak,at=processes.now(),
         due=int(time.time())+delay if delay else 0)
    LOG.info("PlanStep v1 kind=%s state=%s detail=%s checks=%d retry=%d",name,state,code,count,delay)


def tick(store,owner,pool,pending,settings=None):
    global VIEW
    from .dev_engine import WAKE
    from . import portfolio
    for name,(future,key) in list(pending.items()):
        if not future.done():
            continue
        try:
            code,count=future.result()
        except PermissionError:
            code,count="deferred",0
        except Exception as exc:
            LOG.warning("PlanStep error kind=%s type=%s",name,type(exc).__name__)
            code,count="retry",0
        finish(store,key,name,code,count)
        del pending[name]
    revision=pr.installed_revision()
    snapshot=owner_plan.current()
    plan=active(store,owner,revision)
    if plan and owner_plan.current() is not snapshot:
        return 1
    spec=GRAPH.copy()
    graph={n:deps for n,(task,deps) in spec.items() if task in plan}
    current=snapshot
    selected=portfolio.select(current) if plan else {}
    installed=bool("cadence" in selected and pr.TASK in plan and integrated())
    if installed:
        # Do not replay a proposal from a previous release or compare its
        # original base against this newer, already integrated revision.
        for key in ("generate","publish","checks","handoff"):
            graph.pop(key,None)
    follow=bool(installed and plan[pr.TASK].get("next_trial")=="clock-edits-v1")
    if follow:
        graph["controls"]=("media",)
        if not edits.installed() and pr.write_allowed(store,owner):
            graph.update(submit_controls=("controls","drift"),verify_controls=("submit_controls",),
                         report_controls=("verify_controls",))
        spec.update({n:(pr.TASK,deps) for n,deps in graph.items() if n not in spec})
    if "quality" in graph and not council.feedback(store):
        del graph["quality"]
    keys={n:checkpoint(revision,n,plan[spec[n][0]]) for n in graph}
    records={n:read(store,k) for n,k in keys.items()}
    states={n:"running" if n in pending else r.get("state","new") for n,r in records.items()}
    if states.get("quality")=="done" and read(store,"plan:quality").get("stamp")!=mission.plan_version(council.feedback(store)).hex():
        states["quality"]="new"
    wait=30
    for n,row in records.items():
        if states[n]=="retry":
            left=row["due"]-time.time()
            if left<=0:
                states[n]="new"
            else:
                wait=min(wait,left)
    def guard():
        return bool(active(store,owner,revision) and owner_plan.current() is current)
    local = {}
    if settings is not None and selected and guard():
        local=portfolio.cycle(store,settings,owner,revision,current,guard)
    ready_names=ready(graph,states) if guard() else []
    if ready_names:
        # Keep the owner's priorities ahead of any local optimisation.
        rank=lambda n:owner_plan.RANK[plan[spec[n][0]]["priority"]]
        ready_names.sort(key=rank)
        if not pending and TASK in plan and len({rank(n) for n in ready_names})==1:
            ready_names=council.arrange(store,ready_names,graph,states)
    if ready_names and not guard():
        return 1
    for n in ready_names:
        if len(pending)>=6:
            break
        future=pool.submit(execute,store,owner,revision,n,plan[spec[n][0]])
        pending[n]=(future,keys[n])
        states[n]="running"
        future.add_done_callback(lambda _: WAKE.set())
    display=dict(states)
    for n,deps in graph.items():
        if states[n]=="new" and any(display[d] in ("blocked","held") for d in deps):
            display[n]="held"
    steps=[dict(code=n,label=processes.NAMES[n],state=display[n],section=plan[spec[n][0]].get("section",""),**{k:v for k,v in records[n].items()
            if k in ("detail","checks","at","due","model")}) for n in graph]
    draft=read(store,edits.DRAFT if follow else DRAFT)
    if local and guard():
        steps.extend(portfolio.steps(store,revision,current,local))
    syncing=(not revision or getattr(current,"cached",True) or getattr(current,"revision",None)!=revision)
    reason=("sync" if syncing else "idle" if not plan else "running" if pending else "retry" if "retry" in states.values()
            else "blocked" if "blocked" in states.values() else "review" if states.get("handoff")=="done" or states.get("report_controls")=="done" else "idle")
    supported={task for task,_ in GRAPH.values()} | {t["id"] for group in selected.values() for t in group}
    if any(step["state"]=="blocked" for step in steps) and reason=="idle":
        reason="blocked"
    supported &= set(plan)
    next_step = (edits.next_work(current,steps,supported) if not syncing and
                 pr.installed_revision()==revision and owner_plan.current() is current and
                 not store.is_paused() and pr.policy(store,owner) else {})
    from . import frontier
    findings=frontier.guidance(store,revision,current,local) if local and next_step and guard() else []
    from . import audit, audit_work
    brief = {}
    work = {}
    if settings is not None and next_step and guard() and audit.ROOT in plan:
        try:
            work = audit_work.cycle(store,settings,owner,revision,current)
        except Exception as exc:
            LOG.warning("Audit work deferred type=%s",type(exc).__name__)
        if not guard():
            work, next_step, findings = {}, {}, []
    if next_step.get("action") == "extend" and guard():
        completed = dict(audit.EVIDENCE)
        if work and not work["remaining"]:
            # The method is tested in isolation. Keep operational failures separately visible.
            completed.update(audit.LOCAL_CHECKS)
            if work["unique"] is None:
                completed.pop(61,None)
        brief = audit.next_brief(current, spec, display, completed)
        if brief:
            next_step["area"] = brief["area"]
        elif findings:
            next_step["area"] = findings[0]["area"]
    VIEW=dict(steps=steps,reason=reason,studies=findings,brief=brief,work=work,pr=draft.get("number"),head=draft.get("head","")[:12],
              integrated=installed,follow=follow,next=next_step,unsupported=next_step.get("unsupported",0))
    return wait


def monitor(store,settings):
    from .dev_engine import WAKE
    owner,=settings.telegram_allowed_user_ids
    pending={}
    with ThreadPoolExecutor(max_workers=6,thread_name_prefix="plan") as pool:
        while True:
            WAKE.clear()
            wait=30
            try:
                wait=tick(store,owner,pool,pending,settings)
            except Exception as exc:
                LOG.warning("Development scheduler deferred type=%s",type(exc).__name__)
            WAKE.wait(wait)
