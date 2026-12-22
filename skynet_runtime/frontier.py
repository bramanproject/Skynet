"""Look for new engineering work from reproducible local experiments, never from free text."""
from random import Random
from . import dispatch_lab, bench

TOPICS = {
    "loss": ("lipsync", "Разобрать пропуск плавного сдвига"),
    "alarm": ("lipsync", "Отделить склейку от ложного сдвига"),
    "precision": ("lipsync", "Подобрать дополнительные метки внутри паузы"),
    "clock": ("lipsync", "Проверить два последовательных монтажа"),
    "regression": ("engineer", "Проверить ухудшение очереди при неточном прогнозе"),
    "capacity": ("engineer", "Сократить ожидание длинной цепочки этапов"),
    "parallel": ("engineer", "Проверить смену числа свободных исполнителей"),
}


def markers(seed):
    """Daily holdout. Check drift, edits and the effect of replacing rounded data by precise data."""
    from pilots.drift_detector import inspect_markers
    rng=Random(seed+4100)
    cases=unknown=loss=alarms=resolved=0
    sample={}
    for i in range(64):
        n=rng.randrange(9,31)
        rate=rng.choice((120,144,180,240))
        step=1000/rate
        phase=rng.randrange(1,9)/8
        sign=rng.choice((-1,1))
        pause=rng.randrange(20,61)*100
        xs=[j*100+pause*(j>=n//2) for j in range(n)]
        for slide in (False,True):
            exact=[x+step*(phase+sign*(x/xs[-1] if slide else int(j>=n//2))) for j,x in enumerate(xs)]
            rounded=[round(y) for y in exact]
            if i%2:
                rounded[n//3]+=sign*round(step)
                exact[n//3]+=sign*step
            result=inspect_markers(xs,rounded,rate)["progressive"]
            cases+=1
            if result is None:
                unknown+=1
                resolved+=inspect_markers(xs,exact,rate)["progressive"]==slide
                sample.setdefault("precision",i)
            elif result!=slide:
                alarms+=not slide
                loss+=slide
                sample.setdefault("loss" if slide else "alarm",i)
    topic=next((k for k in ("alarm","loss","precision") if k in sample),"clock")
    return dict(topic=topic,seed=seed,example=sample.get(topic),cases=cases,loss=loss,
                alarms=alarms,unknown=unknown,resolved=resolved)


def capacity_trial(wave, graph, costs, slots, root, scale=1):
    """Measure waiting after dependencies are ready, excluding service time."""
    # Extra workers arrive mid-job in a single-slot run. Other pools temporarily
    # shrink to one slot. Both orders see the same external clock.
    changes = ((scale, 3 if slots == 1 else 1), (31 * scale, slots))
    done = dispatch_lab.completion_times(wave, graph, costs, slots, changes)
    wait = 0
    for job in (root, 9, 10, 11):
        ready = max((done[parent] for parent in graph[job]), default=0)
        wait += done[job] - costs[job] - ready
    return max(done.values()), sum(done.values()), wait


def _capacity_replay(original, candidate, graph, estimates, actual, slots, root):
    """Simulated orders only. Freeze the choice before examining actual costs."""
    def compare(costs, scale):
        return tuple(capacity_trial(w, graph, costs, slots, root, scale)
                     for w in (original, candidate))

    def worse(before, after):
        return any(new > old for old, new in zip(before, after))

    veto = candidate != original and worse(*compare(estimates, 1))
    if candidate != original and not veto:
        noise = Random(73703)
        for _ in range(8):
            sample = {k: max(1, round(100*v*noise.uniform(.5, 1.5)))
                      for k, v in estimates.items()}
            if worse(*compare(sample, 100)):
                veto = True
                break
    baseline, proposed = compare(actual, 100)
    selected = baseline if veto else proposed
    return dict(vetoes=int(veto), unguarded=int(worse(baseline, proposed)),
                regressed=int(worse(baseline, selected)), fifo_wait=baseline[2],
                proposed_wait=proposed[2], selected_wait=selected[2])


def batches(seed):
    """Challenge selected dispatch orders with independently perturbed actual costs."""
    rng=Random(seed+5100)
    blind=Random(seed+7100)
    tried=adopted=regressed=0
    example=None
    vetoes=0
    coverage=[0]*6
    # Compare against the same order under a changing pool, separately
    # from the fixed-pool study. No real dispatch decision uses this replay.
    changing = dict(cases=0, vetoes=0, unguarded=0, regressed=0, example=None,
                    fifo_wait=0, proposed_wait=0, selected_wait=0)
    for i in range(24):
        # Simulate different amounts of available capacity without ever
        # resizing the real pool or mutating the live queue.
        slots=1+(i+seed)%6
        coverage[slots-1]+=1
        graph={k:() for k in range(9)}
        graph.update({9:(i%9,),10:(9,),11:(10,8)})
        estimates={k:rng.choice((1,2,7,30,60)) for k in graph}
        names=list(range(9))
        hint=bench.order(names,graph,estimates,bench.forecast(graph,estimates,slots))
        choice,proof=dispatch_lab.learn(names,graph,estimates,slots,hint)
        tried+=proof["trials"]
        adopted+=proof["accepted"]
        vetoes+=bool(proof.get("stress") and not proof["accepted"])
        actual={k:max(1,round(v*100*blind.uniform(.5,1.5))) for k,v in estimates.items()}
        replay = _capacity_replay(names, choice, graph, estimates, actual, slots, i % 9)
        changing["cases"] += 1
        for key, value in replay.items():
            changing[key] += value
        if replay["regressed"] and changing["example"] is None:
            changing["example"] = i
        before,after=(dispatch_lab.evaluate(order,graph,actual,slots) for order in (names,choice))
        if after[0]>before[0] or after[1]>before[1]:
            if example is None:
                example=i
            regressed+=1
    changing["decision"] = "FIFO" if changing["regressed"] else "guarded"
    changing["retained_wait"] = (changing["fifo_wait"] if changing["regressed"]
                                 else changing["selected_wait"])
    topic="regression" if regressed else "parallel" if adopted else "capacity"
    if not regressed and changing["regressed"]:
        topic, example = "regression", changing["example"]
    return dict(topic=topic,seed=seed,example=example,cases=24,tried=tried,
                adopted=adopted,regressed=regressed,capacity=coverage,vetoes=vetoes,changing=changing)


def guidance(store,revision,plan,local):
    from . import autonomy,portfolio
    findings=[]
    selected=portfolio.select(plan)
    for kind in selected:
        if kind not in ("dispatch","cadence"):
            continue
        proof=autonomy.read(store,portfolio.KEY+kind)
        data=proof.get("study",{})
        if (proof.get("revision")!=revision or proof.get("day")!=portfolio.clock().date().isoformat()
                or not local.get(kind) or local[kind]!=proof.get("stamp") or data.get("topic") not in TOPICS):
            continue
        area,label=TOPICS[data["topic"]]
        findings.append(dict(area=area,label=label,topic=data["topic"],cases=data["cases"],
                             seed=data["seed"],example=data.get("example")))
    return sorted(findings,key=lambda x:x["topic"] not in ("alarm","loss","regression"))
