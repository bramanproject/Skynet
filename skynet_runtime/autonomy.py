"""Bounded development graph. Plan fields select local handlers, never commands."""
import ast
import base64
import itertools
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor

from . import department_briefs as briefs, director_pr as pr, mission, owner_plan, processes, senior

LOG = logging.getLogger("skynet")
TASK = "autonomy-20261221"
BRANCH = "director/queue-recovery-v1"
PATH = "tests/test_generated_queue_recovery.py"
DRAFT = "engineering:queue-draft-v1"
GRAPH = {
    "matrix": (TASK, ()), "scheduler": (TASK, ()),
    "generate": (TASK, ("matrix",)), "publish": (TASK, ("generate",)),
    "checks": (TASK, ("publish",)), "handoff": (TASK, ("checks",)),
    "isolation": ("parallel-20261221", ()), "routing": ("routes-20261221", ()),
    "identity": ("mission-20261221", ()), "classifier": ("chat-control-20261220", ()),
    "media": (pr.TASK, ()),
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
    rows = vectors()
    body = '''import unittest
from skynet_runtime.autonomy import ready


class QueueRecovery(unittest.TestCase):
    def test_fork_join_recovery(self):
        graph = {0: (), 1: (), 2: (0, 1)}
        states = ("new", "running", "done", "blocked", "retry")
        cases = [
''' + "".join("            %s,\n" % (row,) for row in rows) + '''        ]
        for a, b, c, paused, mask in cases:
            with self.subTest(snapshot=(a, b, c), paused=paused):
                state = {0: states[a], 1: states[b], 2: states[c]}
                self.assertEqual(ready(graph, state, paused), [i for i in graph if mask & (1 << i)])
'''
    ast.parse(body)
    return body


def read(store, key):
    with store._db_lock:
        row = store.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else {}


def save(store, key, **data):
    with store._db_lock, store.db:
        store.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, json.dumps(data)))


def tasks(plan):
    return {t["id"]: t for t in owner_plan.ordered(plan)
            if t["source"] == "chat" and t["status"] == "doing"}


def active(store, owner, revision):
    from .dev_engine import permitted
    plan = owner_plan.current()
    if (not revision or pr.installed_revision() != revision or not permitted(store, owner)
            or getattr(plan, "cached", True) or not getattr(plan, "revision", None)):
        return {}
    return tasks(plan)


def proposal(store, revision, guard):
    def fresh():
        sha,plan = owner_plan._read()
        if sha != revision or TASK not in tasks(plan) or not guard():
            raise PermissionError
    old = read(store, DRAFT)
    if old.get("stage") == "opened":
        return "done" if old.get("base")==revision else "changed"
    if old:
        # Never replay an ambiguous write. Recover an opened PR by exact refs.
        if old.get("head"):
            prs = pr.github("GET", pr.ROOT+"/pulls?state=open&head="+pr._REPO.split("/")[0]+":"+BRANCH)
            if len(prs)==1 and match(prs[0], old["head"], old["base"]):
                save(store,DRAFT,**dict(old,stage="opened",number=prs[0]["number"]))
                return "done"
        return "uncertain"
    body = generate()
    fresh()
    with store._db_lock, store.db:
        if not store.db.execute("INSERT OR IGNORE INTO settings VALUES(?,?)",
                (DRAFT,json.dumps(dict(stage="creating",base=revision)))).rowcount:
            return "uncertain"
    ref = pr.github("POST",pr.ROOT+"/git/refs",dict(ref="refs/heads/"+BRANCH,sha=revision))
    if ref["ref"]!="refs/heads/"+BRANCH or ref["object"]["sha"]!=revision:
        return "uncertain"
    fresh()
    change = dict(branch=dict(repositoryNameWithOwner=pr._REPO,branchName=BRANCH),expectedHeadOid=revision,
                  message=dict(headline="Check queue recovery against fork and join cases"),
                  fileChanges=dict(additions=[dict(path=PATH,contents=base64.b64encode(body.encode()).decode())]))
    oid = pr.github("POST","/graphql",dict(query=pr.MUTATION,variables=dict(input=change)))["data"]["createCommitOnBranch"]["commit"]["oid"]
    if not pr.re.fullmatch("[0-9a-f]{40}",oid) or oid==revision:
        return "uncertain"
    save(store,DRAFT,stage="committed",base=revision,head=oid)
    fresh()
    draft = pr.github("POST",pr.ROOT+"/pulls",dict(base=pr._BRANCH,head=BRANCH,draft=True,
        title="Director · recovery and independent progress of the queue",
        body="250 synthetic cases. Tests only. Review before integration."))
    if not match(draft,oid,revision):
        return "uncertain"
    save(store,DRAFT,stage="opened",base=revision,head=oid,number=draft["number"])
    LOG.info("QueueDraft v1 pr=%d sha=%s cases=250",draft["number"],oid)
    return "done"


def match(draft,oid,base):
    return (type(draft["number"]) is int and draft["number"]>0 and draft["head"]["sha"]==oid
            and draft["head"]["ref"]==BRANCH and draft["head"]["repo"]["full_name"]==pr._REPO
            and draft["base"]["sha"]==base and draft["base"]["ref"]==pr._BRANCH)


def check_ci(draft):
    head = draft["head"]
    info = pr.github("GET",pr.ROOT+"/pulls/"+str(draft["number"]))
    if not match(info,head,draft["base"]) or info["state"]!="open":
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
            and r["path"]==".github/workflows/tests.yml" and r["head_branch"]==BRANCH]
    if not runs or any(r["status"]!="completed" for r in runs):
        return "waiting"
    return "done" if all(r["conclusion"]=="success" for r in runs) else "failed"


def experiment(name, revision):
    if name=="matrix":
        return len(vectors())
    if name=="generate":
        generate()
        return 250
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
        from . import dev_engine
        if len({pr.PATH,dev_engine.PATH,PATH})!=3 or len({pr._BRANCH,pr.BRANCH,dev_engine.BRANCH,BRANCH})!=4:
            raise ValueError
        return 2
    raise ValueError


def execute(store, owner, revision, name, task):
    from . import dev_engine
    def guard():
        return active(store,owner,revision).get(task["id"])==task
    if not guard():
        return "stale",0
    if name=="scheduler":
        result=senior.review(store,name,senior.SPEC,guard)
        return ("done" if result=="queued" else result),0
    if name in ("classifier","media"):
        dev_engine.run(store,owner,name,revision)
        return ("done" if guard() else "stale"),0
    with processes.track(name) as event:
        code="done"
        if name=="publish":
            code=proposal(store,revision,guard)
        elif name=="checks":
            code=check_ci(read(store,DRAFT))
        elif name=="handoff":
            draft=read(store,DRAFT)
            code=check_ci(draft)
            if code=="done" and guard():
                if not pr.owner_cycle.put(store,"queue-"+draft["head"][:24],"report","Автономность · тесты очереди",
                    "Директор создал 250 сценариев для паузы, параллельных задач и повторного запуска. "
                    f"Проверки GitHub прошли для PR №{draft['number']} ({draft['head'][:12]}). "
                    "Требуется независимая проверка перед включением в рабочую ветку."):
                    code="delivery"
        else:
            event["checks"]=experiment(name,revision)
        if not guard():
            code="stale"
        event["status"]={"done":"done","waiting":"deferred","stale":"deferred"}.get(code,"blocked")
        return code,event["checks"]


def checkpoint(revision,name,task):
    config=senior.configured() if name=="scheduler" else ""
    return "graph:v1:"+name+":"+revision+":"+mission.plan_version([task,config]).hex()[:24]


def finish(store,key,name,code,count):
    attempts=read(store,key).get("attempts",0)+1
    delay=0
    if code=="waiting" and attempts<45:
        delay=min(60,5*attempts)
    elif code in ("retry","rate","quota","budget","delivery","off") and attempts<=6:
        delay=min(3600,(300 if code in ("quota","budget","off") else 10)*2**(attempts-1))
    state="retry" if delay else "done" if code=="done" else "blocked"
    save(store,key,state=state,detail=code,checks=count,attempts=attempts,at=processes.now(),
         due=int(time.time())+delay if delay else 0, model=senior.USED if name=="scheduler" and state=="done" else "")
    LOG.info("PlanStep v1 kind=%s state=%s detail=%s checks=%d retry=%d",name,state,code,count,delay)


def tick(store,owner,pool,pending):
    global VIEW
    from .dev_engine import WAKE
    for name,(future,key) in list(pending.items()):
        if not future.done():
            continue
        try:
            code,count=future.result()
        except PermissionError:
            code,count="changed",0
        except Exception as exc:
            LOG.warning("PlanStep error kind=%s type=%s",name,type(exc).__name__)
            code,count="retry",0
        if code!="stale":
            finish(store,key,name,code,count)
        del pending[name]
    revision=pr.installed_revision()
    plan=active(store,owner,revision)
    graph={n:deps for n,(task,deps) in GRAPH.items() if task in plan}
    keys={n:checkpoint(revision,n,plan[GRAPH[n][0]]) for n in graph}
    records={n:read(store,k) for n,k in keys.items()}
    states={n:"running" if n in pending else r.get("state","new") for n,r in records.items()}
    wait=30
    for n,row in records.items():
        if states[n]=="retry":
            left=row["due"]-time.time()
            if left<=0:
                states[n]="new"
            else:
                wait=min(wait,left)
    for n in ready(graph,states):
        if len(pending)>=6:
            break
        future=pool.submit(execute,store,owner,revision,n,plan[GRAPH[n][0]])
        pending[n]=(future,keys[n])
        states[n]="running"
        future.add_done_callback(lambda _: WAKE.set())
    steps=[dict(code=n,label=processes.NAMES[n],state=states[n],**{k:v for k,v in records[n].items()
            if k in ("detail","checks","at","due","model")}) for n in graph]
    draft=read(store,DRAFT)
    reason=("sync" if not plan and getattr(owner_plan.current(),"cached",True) else "idle" if not plan else "running" if pending else "retry" if "retry" in states.values()
            else "blocked" if "blocked" in states.values() else "review" if states.get("handoff")=="done" else "idle")
    VIEW=dict(steps=steps,reason=reason,pr=draft.get("number"),head=draft.get("head","")[:12],
              unsupported=len(set(plan)-{t for t,_ in GRAPH.values()}))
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
                wait=tick(store,owner,pool,pending)
            except Exception as exc:
                LOG.warning("Development scheduler deferred type=%s",type(exc).__name__)
            WAKE.wait(wait)
