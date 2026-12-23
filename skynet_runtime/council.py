"""Evidence-driven model routing with a private, resumable notebook."""
import hashlib
from pathlib import Path
import logging
from . import bench, senior, processes, owner_cycle

LOG=logging.getLogger("skynet")
LABEL={"queue":"Порядок этапов", "drift":"Дрейф липсинка"}
VERSION="bench-"+hashlib.sha256(Path(bench.__file__).read_bytes()).hexdigest()[:12]


def _io():
    from . import autonomy
    return autonomy.read,autonomy.save


def key(area):
    return "notebook:"+VERSION+":"+area


def snapshot(store,area):
    read,_=_io()
    book=read(store,key(area))
    if not book:
        return {}
    return {k:book[k] for k in ("area","phase","at","calls","expert","result","stress","decision","case") if k in book}


def prior(store,area):
    # No raw owner requests or task titles; the only model-written fields are
    # validated decisions from the previous experiment in this same subject.
    read,_=_io()
    last=read(store,"lessons:"+area)
    record=last.get("continuation",{})
    # Keep a single bounded handoff, not a recursive transcript.
    return {r:senior.checked(area,record[r]) for r in ("hypothesis","challenge","resolve","verify") if r in record} | {
        k:record[k] for k in ("result","decision","stress") if k in record}


def stress(area,risk,method):
    if area==bench.QUEUE:
        n={"starvation":22,"long_chain":17,"burst":28,"tie":12}[risk]
        graph={j:((j-1,) if j>1 and j%4 and risk!="burst" else ()) for j in range(n)}
        costs={j:1 if risk=="tie" else 100 if j==0 else j%4+1 for j in graph}
        policy=bench.forecast(graph,costs,4) if method=="forecast" else method
        a,b=bench.simulate(graph,costs,4,"FIFO"),bench.simulate(graph,costs,4,policy)
        return dict(risk=risk,checks=n,passTest=all(y<=x for x,y in zip(a,b)),before=a,after=b)
    false=total=0
    for speech,motion,rate,truth in bench.samples(4):
        if risk=="rate" and rate==int(rate):
            continue
        total+=1
        if risk=="outlier":
            motion[3]+=900/rate
        elif risk=="jitter":
            motion=[y+(-1)**i for i,y in enumerate(motion)]
        elif risk=="step":
            # Fresh isolated step series is a negative control for drift.
            motion=[x+(1000/rate if i>=len(speech)//2 else 0) for i,x in enumerate(speech)]
            truth=False
        false+=(abs(bench.drift(speech,motion,rate,method))>.5)!=truth
    return dict(risk=risk,checks=total,errors=false,passTest=false==0)


def run(store,area,guard):
    read,save=_io()
    uid=key(area)
    book=read(store,uid) or dict(area=area,calls=0,expert="pending",case=VERSION,previous=prior(store,area))
    def persist(phase):
        if not guard():
            raise PermissionError
        book.update(phase=phase,at=processes.now())
        save(store,uid,**book)
    def ask(role,data):
        if role in book:
            return "done"
        persist(role)
        with processes.track(role) as event:
            code,note=senior.decision(store,area,role,data,guard)
            if code!="done":
                event["status"]="deferred" if code in ("rate","budget","quota","deferred") else "blocked"
                return code
            book[role]=note
            book["calls"]+=1
            if role=="resolve":
                book["expert"]="consulted"
            persist(role)
        return "done"
    if book.get("phase")=="complete":
        return "done",book["result"]["checks"]
    from . import owner_plan
    if owner_plan.main_connected():
        # A plan migration may reuse completed evidence, never initiate a new model turn.
        return "off", 0
    methods=bench.METHODS[area]
    for role,split in (("hypothesis",0),("challenge",1)):
        if role in book:
            continue
        with processes.track("benchmark") as event:
            field=("trial","counter")[split]
            book[field]={k:list(bench.score(area,k,split)) for k in methods}
            event["checks"]=96 if area==bench.SYNC else 48
        packet={k:book[k] for k in ("case","previous","trial","hypothesis","counter") if k in book}
        code=ask(role,packet)
        if code!="done":
            return code,0
    packet={k:book[k] for k in ("case","previous","trial","hypothesis","challenge","counter")}
    if senior.needs_expert(area,packet):
        book["expert"]="needed"
        for role in ("resolve","verify"):
            if role=="verify":
                packet["resolve"]=book["resolve"]
                book["expert"]="consulted"
            code=ask(role,packet)
            if code!="done":
                return code,0
    else:
        book["expert"]="saved"
    if "result" not in book:
        persist("validate")
        with processes.track("validate") as event:
            # Models supply alternatives and stress cases. Only measured improvements count.
            ranking=[book[r]["method"] for r in ("resolve","challenge","hypothesis") if r in book]
            ranking+=list(methods)
            rows={m:[a+b for a,b in zip(book["trial"][m],book["counter"][m])] for m in ranking}
            selected=bench.best(area,rows)
            book["result"]=bench.validate(area,selected)
            risks=list(dict.fromkeys(book[r]["risk"] for r in ("verify","resolve","challenge","hypothesis") if r in book))
            book["stress"]=[stress(area,r,selected) for r in risks]
            event["checks"]=book["result"]["checks"]+sum(s["checks"] for s in book["stress"])
            book["decision"]="tested" if book["result"]["accepted"] and all(s["passTest"] for s in book["stress"]) else "hold"
        persist("report")
    result=book["result"]
    chosen=result["method"]
    if not guard():
        return "stale",0
    continuation={r:book[r] for r in ("hypothesis","challenge","resolve","verify","result","decision","stress") if r in book}
    save(store,"lessons:"+area,continuation=continuation)
    before,after=result["before"],result["after"]
    if area==bench.QUEUE:
        measured=f"Сумма времени до завершения этапов в симуляции {before[1]} → {after[1]} условных единиц. Полное время {before[0]} → {after[0]}."
    else:
        measured=f"Синтетические метки. Ложные тревоги {before[0]} → {after[0]}, пропуски {before[1]} → {after[1]}. Видео не использовалось."
    note="Сложный выбор дополнительно проверила Astra." if "resolve" in book else "Для решения хватило DeepSeek и измерений."
    action=("Контроль пройден. " + ("Порядок готовых шагов можно менять только при выигрыше прогноза." if area==bench.QUEUE else "Далее проверка черновика в GitHub.")
            if book["decision"]=="tested" else "Есть риск регрессии. Результат не применяется.")
    if not owner_cycle.put(store,"bench-"+VERSION+"-"+area,"report","Разработка · "+LABEL[area],
            f"{measured} На контроле {result['checks']} примеров. {note} {action}"):
        return "delivery",0
    persist("complete")
    LOG.info("PlanLab v1 area=%s decision=%s method=%s before=%s after=%s checks=%d expert=%s calls=%d",
             area,book["decision"],chosen,before,after,result["checks"],book["expert"],book["calls"])
    return "done",result["checks"]


def arrange(store,names,graph,states):
    """Only use the validated method on finite, equal-priority batches."""
    if len(names)<2:
        return names
    from . import portfolio, owner_plan, director_pr
    plan=owner_plan.current()
    if "dispatch" in portfolio.select(plan):
        if not portfolio.use_forecast(store,director_pr.installed_revision(),plan):
            return names
    else:
        evidence=snapshot(store,bench.QUEUE)
        if (evidence.get("decision")!="tested" or evidence.get("phase")!="complete"
                or evidence["result"]["method"]!="forecast"):
            return names
    pending={n:tuple(d for d in deps if states[d]!="done") for n,deps in graph.items()
             if states[n]=="new" and all(states[d] in ("new","done") for d in deps)}
    while any(d not in pending for deps in pending.values() for d in deps):
        pending={k:v for k,v in pending.items() if all(d in pending for d in v)}
    costs={n:{"queue":40,"drift":40,"publish":6,"checks":3,"handoff":2}.get(n,1) for n in pending}
    if not set(names)<=set(pending):
        return names
    method=bench.forecast(pending,costs,6)
    proposal=bench.order(names,pending,costs,method)
    if len(names)<=6:
        return proposal
    from . import dispatch_lab
    chosen,proof=dispatch_lab.learn(names,pending,costs,6,proposal)
    if proof:
        LOG.info("DispatchSearch v1 options=%d checks=%d adopted=%d before=%s candidate=%s",
                 proof["trials"],proof["checks"],proof["accepted"],proof["before"],proof["candidate"])
    return chosen


def feedback(store):
    """Measure live dialogue delivery locally. Never read a prompt, response or customer identifier."""
    with store._db_lock:
        rows=store.db.execute("""SELECT j.id,j.status,
            COALESCE((SELECT min(n.status='sent') AND min(n.part)=0 AND max(n.part)+1=count(*)
                      FROM notification_outbox n WHERE n.job_id=j.id AND n.recipient=j.owner_telegram_user_id),0),
            (SELECT value FROM settings WHERE key='chat-rating:'||j.id)
            FROM jobs j WHERE j.kind='deepseek_chat' AND j.status IN ('done','failed','dead_letter')
            ORDER BY j.id DESC LIMIT 100""").fetchall()
    return [list(x) for x in rows]


def update_quality(store,guard):
    from .mission import plan_version
    read,save=_io()
    rows=feedback(store)
    before=read(store,"plan:quality")
    if not rows or before.get("stamp")==plan_version(rows).hex():
        return 0
    total=len(rows)
    bad=sum(status!="done" for _,status,_,_ in rows)
    delivered=sum(status=="done" and sent for _,status,sent,_ in rows)
    negative=sum(mark=="-" for _,_,_,mark in rows)
    positive=sum(mark=="+" for _,_,_,mark in rows)
    if not guard() or rows!=feedback(store):
        return 0
    save(store,"plan:quality",total=total,negative=negative,positive=positive,failed=bad,
         delivered=delivered,stamp=plan_version(rows).hex(),at=processes.now())
    LOG.info("PlanQuality v1 samples=%d sent=%d failed=%d positive=%d negative=%d",
             total,delivered,bad,positive,negative)
    return total
