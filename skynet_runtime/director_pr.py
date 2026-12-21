"""Single-purpose pilot. Only a new regression test on an isolated, non-deploy branch."""
import base64
from contextlib import closing
import http.client
import json
import logging
import os
import re
import time
from . import owner_cycle, owner_plan, senior
from .director_core import _BRANCH, _REPO, installed_revision
from .release import MUTATION

LOG=logging.getLogger("skynet")
TASK="media-20261221"
PATH="tests/test_director_cadence.py"
BRANCH="director/media-cadence-v1"
ROOT="/repos/"+_REPO
PATCH='''import unittest
from skynet_runtime.media_sync import measure


class CadenceRegression(unittest.TestCase):
    def test_subframe_drift_crossing_half_a_frame(self):
        for fps in (24000/1001,30000/1001,60000/1001):
            with self.subTest(fps=fps):
                step=1000/fps
                frames=[round(i*step,3) for i in range(240)]
                speech=frames[10:220:20]
                aligned=measure(frames,speech,speech,fps)
                self.assertFalse(aligned["wrong_rate"] or aligned["gaps"] or aligned["shifted"])
                motion=[s+i*step*.06 for i,s in enumerate(speech)]
                self.assertFalse(measure(frames,speech[:9],motion[:9],fps)["shifted"])
                drift=measure(frames,speech,motion,fps)
                self.assertTrue(drift["shifted"])
                self.assertLess(drift["offset_ms"],step/2)
                self.assertEqual(measure(frames[:90]+frames[91:],speech,motion,fps)["gaps"],[90])
'''
KEY="director-pr:v1"


def policy(store, owner):
    for row in store.director_records(owner):
        if row["kind"]=="decision":
            rule=row["text"].casefold()
            if rule in ("разработка стоп","разработка pr"):
                return rule=="разработка pr"
    return True


def github(method,path,data=None):
    with closing(http.client.HTTPSConnection("api.github.com",timeout=12)) as c:
        c.request(method,path,json.dumps(data).encode() if data else None,
                  {"Authorization":"Bearer "+os.environ["SKYNET_GITHUB_TOKEN"],"User-Agent":"Skynet-Director",
                   "Accept":"application/vnd.github+json","Content-Type":"application/json"})
        r=c.getresponse()
        if r.status not in (200,201):
            raise RuntimeError("http-"+str(r.status))
        result=json.loads(r.read(524289))
        if isinstance(result,dict) and result.get("errors"):
            raise RuntimeError("graphql")
        return result


def eligible(plan):
    return any(t["id"]==TASK and t["source"]=="chat" and t.get("pilot")=="cadence-v1"
               for t in owner_plan.ordered(plan))


def save(store,state):
    with store._db_lock, store.db:
        store.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",(KEY,json.dumps(state)))


def load(store):
    with store._db_lock:
        row=store.db.execute("SELECT value FROM settings WHERE key=?",(KEY,)).fetchone()
    return json.loads(row[0]) if row else {}


def pilot(store,owner):
    state=load(store)
    if state.get("stage") in ("opened","blocked") or not eligible(owner_plan.current()):
        return
    sha=installed_revision()
    def guard():
        if (store.is_paused() or not policy(store,owner) or not owner_plan.enabled()
                or not sha or installed_revision()!=sha):
            raise PermissionError
    guard()
    current,plan=owner_plan._read()
    if current!=sha or not eligible(plan):
        return
    guard()
    if state:
        # A crash after dispatch is ambiguous. Never force-push or replay writes.
        raise RuntimeError("reconcile")
    save(store,dict(stage="creating",base=sha))
    ref=github("POST",ROOT+"/git/refs",dict(ref="refs/heads/"+BRANCH,sha=sha))
    if ref.get("ref")!="refs/heads/"+BRANCH or ref["object"]["sha"]!=sha:
        raise ValueError
    guard()
    change=dict(branch=dict(repositoryNameWithOwner=_REPO,branchName=BRANCH),
                expectedHeadOid=sha,message=dict(headline="Test drift at fractional frame rates"),
                fileChanges=dict(additions=[dict(path=PATH,contents=base64.b64encode(PATCH.encode()).decode())]))
    oid=github("POST","/graphql",dict(query=MUTATION,variables=dict(input=change)))["data"]["createCommitOnBranch"]["commit"]["oid"]
    if not re.fullmatch("[0-9a-f]{40}",oid) or oid==sha:
        raise ValueError
    save(store,dict(stage="committed",base=sha,head=oid))
    current,plan=owner_plan._read()
    guard()
    if current!=sha or not eligible(plan):
        raise RuntimeError("moved")
    pr=github("POST",ROOT+"/pulls",dict(base=_BRANCH,head=BRANCH,draft=True,
        title="Director · fractional FPS and progressive lip-sync drift",
        body="media-20261221. Synthetic markers only. Check both CI jobs and review before integration."))
    n=pr["number"]
    if (type(n) is not int or n<1 or pr["head"]["sha"]!=oid or pr["base"]["sha"]!=sha
            or pr["base"]["ref"]!=_BRANCH or pr["head"]["ref"]!=BRANCH):
        raise ValueError
    save(store,dict(stage="opened",number=n,base=sha,head=oid))
    LOG.info("DirectorPR v1 stage=opened pr=%d sha=%s",n,oid)
    owner_cycle.put(store,"director-cadence-v1","report","Разработка · липсинк",
        f"Открыт черновик https://github.com/{_REPO}/pull/{n} · {oid[:12]}. Ожидается CI и независимая проверка.")
    if policy(store,owner):
        senior.review(store,"review",PATCH)


def monitor(store,settings):
    from . import development
    owner,=settings.telegram_allowed_user_ids
    previous=None
    while True:
        try:
            if not store.is_paused() and policy(store,owner) and owner_plan.enabled():
                LOG.info("DirectorPolicy v1 sha=%s mode=pr",installed_revision())
                try:
                    pilot(store,owner)
                except Exception as error:
                    state=load(store)
                    if state.get("stage") in ("creating","committed"):
                        reason=str(error) if re.fullmatch(r"http-\d{3}|graphql|reconcile|moved",str(error)) else "unconfirmed"
                        save(store,dict(state,stage="blocked",reason=reason))
                        LOG.warning("DirectorPR v1 stage=blocked reason=%s",reason)
                        owner_cycle.put(store,"director-cadence-blocked-v1","report","Проверка ветки директора",
                            "Создание PR не подтверждено · "+reason+". Нужна сверка GitHub через ChatGPT. Повторной записи нет.")
                    else:
                        LOG.warning("Director cycle deferred type=%s",type(error).__name__)
                with store._db_lock:
                    row=store.db.execute("SELECT value FROM settings WHERE key=?",(development.KEY,)).fetchone()
                signal=json.loads(row[0]) if row else {}
                rec=signal.get("record",{})
                if rec.get("sha")==installed_revision() and signal.get("mentor_at")!=getattr(monitor,"at",None):
                    monitor.at=signal["mentor_at"]
                    if policy(store,owner):
                        senior.repeated(store,rec.get("mentor"),previous)
                    previous=rec.get("mentor")
            else:
                LOG.info("DirectorPolicy v1 sha=%s mode=stop",installed_revision())
        except Exception as error:
            LOG.warning("Director monitor deferred type=%s",type(error).__name__)
        time.sleep(300)
