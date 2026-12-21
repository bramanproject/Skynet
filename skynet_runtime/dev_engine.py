"""Local experiments. Only fixed Python templates and measured numbers can enter a draft."""
import ast
import base64
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from . import director_pr as pr, owner_plan, processes, media_sync, text_lab, senior

LOG=logging.getLogger("skynet")
KEY="engineering:boundary-v1"
PATH="tests/test_generated_sync_boundaries.py"
BRANCH="director/sync-boundaries-v1"
WAKE=threading.Event()


def media():
    # Find the closest distinct passing / failing offsets at microsecond precision.
    rows=[]
    for rate in (24,25,30,50,60,120,24000/1001,30000/1001,60000/1001):
        step=1000/rate
        frames=[round(i*step,6) for i in range(80)]
        for sign in (-1,1):
            lo,hi=0,round(step*1000)
            while hi-lo>1:
                mid=(lo+hi)//2
                r=media_sync.measure(frames,[500],[500+sign*mid/1000],rate)
                if r["shifted"]:
                    hi=mid
                else:
                    lo=mid
            if not lo-1e-6 <= step*500 <= hi+1e-6:
                raise ValueError("Unexpected boundary")
            rows.append((rate,sign*lo,sign*hi))
    return rows


def classifier():
    _,report=text_lab.experiment()
    if report.get("cycle_error"):
        raise ValueError("Training rejected")
    scores=report["cycle"]["scores"]
    return {lang:[scores[lang][stage]["correct"] for stage in ("before","after")] for lang in ("ru","en")}


def candidate(rows):
    if len(rows)!=18 or any(len(r)!=3 or not all(type(v) in (float,int) and abs(v)<100000 for v in r) for r in rows):
        raise ValueError
    body="""import unittest
from skynet_runtime.media_sync import measure


class SyncBoundary(unittest.TestCase):
    def test_signed_offsets_one_microsecond_apart(self):
        cases = [
"""+ "".join("            "+repr(tuple(row))+",\n" for row in rows)+"""        ]
        for fps, inside, outside in cases:
            with self.subTest(fps=fps, offset=inside):
                frames = [round(i * (1000 / fps), 6) for i in range(80)]
                self.assertEqual(abs(outside - inside), 1)
                for us, shifted in ((inside, False), (outside, True)):
                    result = measure(frames, [500], [500 + us / 1000], fps)
                    self.assertEqual(result["shifted"], shifted)
                    self.assertFalse(result["gaps"] or result["wrong_rate"])
"""
    ast.parse(body)
    return body


def state(store):
    with store._db_lock:
        row=store.db.execute("SELECT value FROM settings WHERE key=?",(KEY,)).fetchone()
    return json.loads(row[0]) if row else {}


def save(store,**data):
    with store._db_lock,store.db:
        store.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",(KEY,json.dumps(data)))


def permitted(store,owner):
    return not store.is_paused() and pr.policy(store,owner) and owner_plan.enabled()


def propose(store,owner,rows):
    if state(store) or not permitted(store,owner):
        return
    sha=pr.installed_revision()
    if not sha:
        return
    body=candidate(rows)
    def guard():
        head,plan=owner_plan._read()
        if (head!=sha or not pr.eligible(plan) or not permitted(store,owner)
                or pr.installed_revision()!=sha):
            raise PermissionError
    guard()
    # Persist intent before a write. An ambiguous response must never cause a replay.
    with store._db_lock,store.db:
        if not store.db.execute("INSERT OR IGNORE INTO settings VALUES(?,?)",
                (KEY,json.dumps(dict(stage="creating",base=sha)))).rowcount:
            return
    with processes.track("proposal") as result:
        ref=pr.github("POST",pr.ROOT+"/git/refs",dict(ref="refs/heads/"+BRANCH,sha=sha))
        if ref.get("ref")!="refs/heads/"+BRANCH or ref["object"]["sha"]!=sha:
            raise ValueError
        guard()
        change=dict(branch=dict(repositoryNameWithOwner=pr._REPO,branchName=BRANCH),expectedHeadOid=sha,
                    message=dict(headline="Exercise both sides of measured lip-sync thresholds"),
                    fileChanges=dict(additions=[dict(path=PATH,contents=base64.b64encode(body.encode()).decode())]))
        oid=pr.github("POST","/graphql",dict(query=pr.MUTATION,variables=dict(input=change)))["data"]["createCommitOnBranch"]["commit"]["oid"]
        if not pr.re.fullmatch("[0-9a-f]{40}",oid) or oid==sha:
            raise ValueError
        save(store,stage="committed",base=sha,head=oid)
        guard()
        draft=pr.github("POST",pr.ROOT+"/pulls",dict(base=pr._BRANCH,head=BRANCH,draft=True,
             title="Director · measured lip-sync thresholds at nine frame rates",
             body="media-20261221. Generated from synthetic markers, both signs, 36 boundary checks. Review before integration."))
        number=draft["number"]
        if (type(number) is not int or number<=0 or draft["head"]["sha"]!=oid or draft["base"]["sha"]!=sha
                or draft["head"]["ref"]!=BRANCH or draft["base"]["ref"]!=pr._BRANCH):
            raise ValueError
        save(store,stage="opened",base=sha,head=oid,number=number)
        result.update(status="opened",checks=36)
        LOG.info("DevelopmentDraft v1 pr=%d sha=%s checks=36",number,oid)
        pr.owner_cycle.put(store,"sync-boundaries-v1","report","Липсинк · границы рассинхронизации",
            f"Директор подготовил 36 проверок на синтетических метках. Черновик https://github.com/{pr._REPO}/pull/{number}. Требуется проверка.")


def run(store,owner,kind,revision):
    if not permitted(store,owner):
        return
    with processes.track(kind) as result:
        data=media() if kind=="media" else classifier()
        result["checks"]=len(data)*2 if kind=="media" else 2
        if not permitted(store,owner) or revision!=pr.installed_revision():
            result["status"]="deferred"
            return
        with store._db_lock,store.db:
            store.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",
                ("experiment:"+kind,json.dumps(dict(sha=revision,result=data))))
    if kind=="media":
        propose(store,owner,data)


def monitor(store,settings):
    owner,=settings.telegram_allowed_user_ids
    completed={}
    pending={}
    retry={}
    def finish(f):
        WAKE.set()
    with ThreadPoolExecutor(max_workers=3,thread_name_prefix="experiment") as pool:
        while True:
            WAKE.clear()
            try:
                for name in list(pending):
                    f,stamp=pending[name]
                    if f.done():
                        del pending[name]
                        if f.exception():
                            retry[name]=time.monotonic()+300
                            LOG.warning("Development deferred kind=%s type=%s",name,type(f.exception()).__name__)
                        elif name=="audit" and f.result() in ("budget","quota","deferred","off"):
                            retry[name]=time.monotonic()+900
                        else:
                            completed[name]=stamp
                plan=owner_plan.current()
                revision=pr.installed_revision()
                if revision and permitted(store,owner) and not getattr(plan,"cached",False):
                    ids={t["id"] for t in owner_plan.ordered(plan) if t["source"]=="chat"}
                    for name,task in (("media",pr.TASK),("classifier","chat-control-20261220")):
                        stamp=(revision,task in ids)
                        if task not in ids:
                            completed.pop(name,None)
                        elif name not in pending and completed.get(name)!=stamp and time.monotonic()>=retry.get(name,0):
                            f=pool.submit(run,store,owner,name,revision)
                            pending[name]=f,stamp
                            f.add_done_callback(finish)
                    if senior.limits() and pr.load(store).get("stage")=="opened" and "audit" not in pending and "audit" not in completed and time.monotonic()>=retry.get("audit",0):
                        f=pool.submit(senior.review,store,"review",pr.PATCH)
                        pending["audit"]=f,revision
                        f.add_done_callback(finish)
            except Exception as error:
                LOG.warning("Development scheduler deferred type=%s",type(error).__name__)
            WAKE.wait(30)
