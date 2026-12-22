"""Optimise one ready wave. A local search may only permute existing work."""
from random import Random


def evaluate(wave, graph, costs, slots):
    """Simulate the first wave, then use dependency order without inventing work."""
    done = completion_times(wave, graph, costs, slots)
    return max(done.values(), default=0), sum(done.values())


def completion_times(wave, graph, costs, slots, changes=()):
    """Replay (time, capacity) events without interrupting jobs already running."""
    if type(slots) is not int or slots < 1:
        raise ValueError("invalid capacity")
    previous = 0
    for at, capacity in changes:
        if type(at) is not int or at <= previous or type(capacity) is not int or capacity < 1:
            raise ValueError("invalid capacity schedule")
        previous = at
    event = 0
    if len(set(wave))!=len(wave) or set(wave)!={k for k,v in graph.items() if not v}:
        raise ValueError("invalid wave")
    order=list(wave)+[x for x in graph if graph[x]]
    running,done={},{}
    now=0
    while len(done)<len(graph):
        if event < len(changes) and changes[event][0] == now:
            slots = changes[event][1]
            event += 1
        for x in order:
            if len(running)>=slots:
                break
            if x not in done and x not in running and all(k in done for k in graph[x]):
                running[x]=now+costs[x]
        if not running:
            raise ValueError("invalid graph")
        now=min(running.values())
        if event < len(changes):
            now = min(now, changes[event][0])
        for x in list(running):
            if running[x]==now:
                done[x]=running.pop(x)
    return done


def delays(original, candidate, estimates, slots):
    """Stress correlated forecast errors, not just independent random noise."""
    moved=set(candidate[:slots])-set(original[:slots])
    delayed=set(original[:slots])-set(candidate[:slots])
    for group in (moved,delayed):
        if group:
            yield {x:v*(3 if x in group else 1) for x,v in estimates.items()}
    # Simultaneous high/low costs expose failures near a change of slot.
    # A separate, reproducible stream never participates in ranking.
    rng=Random(550137)
    for _ in range(64):
        yield {key:value*(1+2*rng.getrandbits(1)) for key,value in estimates.items()}


def learn(names,graph,estimates,slots,suggestion):
    """Search swaps under nominal costs. Reserve a separate set of perturbed costs for veto only."""
    original=list(names)
    if not 1<=slots<len(names)<=16 or len(graph)>32:
        return original,{}
    if len(names)!=len(suggestion) or set(names)!=set(suggestion):
        raise ValueError("unexpected job")
    before=evaluate(original,graph,estimates,slots)
    candidates=[list(suggestion)]
    for basis in (original,list(suggestion)):
        for i in range(slots):
            for j in range(slots,len(basis)):
                trial=basis.copy()
                trial[i],trial[j]=trial[j],trial[i]
                candidates.append(trial)
    best=original
    score=before
    for trial in candidates:
        result=evaluate(trial,graph,estimates,slots)
        if result[0]<=before[0] and result[1]<before[1] and result[::-1]<score[::-1]:
            best,score=trial,result
    proof=dict(trials=len(candidates),before=list(before),candidate=list(score),checks=0,accepted=False)
    if best==original:
        return original,proof
    # Holdouts are never used to re-rank a rejected alternative.
    rng=Random(344019)
    for _ in range(32):
        costs={x:max(1,round(v*100*rng.uniform(.5,1.5))) for x,v in estimates.items()}
        old,new=(evaluate(w,graph,costs,slots) for w in (original,best))
        proof["checks"]+=1
        if new[0]>old[0] or new[1]>=old[1]:
            return original,proof
    proof["stress"]=0
    for costs in delays(original,best,estimates,slots):
        old,new=(evaluate(w,graph,costs,slots) for w in (original,best))
        proof["stress"]+=1
        if new[0]>old[0] or new[1]>=old[1]:
            return original,proof
    proof["accepted"]=True
    return best,proof
