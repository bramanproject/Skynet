"""Deterministic offline benchmarks. No executable content is accepted from a model."""
from functools import lru_cache
from itertools import product
from statistics import median
from random import Random
from math import isfinite

QUEUE = "queue"
SYNC = "drift"
GOALS = {
    QUEUE: "Порядок готовых этапов равного приоритета. Уменьшить среднее время до результатов без роста общего времени. Меньше потери лучше. Методы FIFO, shortest, critical, unlock и forecast (прогноз длительности с проверкой по сравнению с FIFO). Первая метрика — полное время, вторая — сумма времён завершения. Риск задержки длинной цепочки.",
    SYNC: "Отличить постепенный дрейф звука от постоянного смещения, ступени и одиночного выброса. Методы endpoints, thirds, pairs. Первое число потерь — ложные тревоги, второе — пропуски. Минимизировать оба."
}
METHODS = {QUEUE: ("FIFO","shortest","critical","unlock","forecast"), SYNC: ("endpoints","thirds","pairs")}
RISKS = {QUEUE: ("starvation","long_chain","burst","tie"), SYNC: ("outlier","step","jitter","rate")}


def order(names,graph,costs,method):
    """Reorder only jobs that are already runnable, never add a job."""
    if method=="FIFO":
        return list(names)
    if method not in METHODS[QUEUE]:
        raise ValueError
    @lru_cache(None)
    def rank(n):
        return costs[n]+max((rank(k) for k,v in graph.items() if n in v),default=0)
    def key(n):
        if method=="shortest":
            return costs[n]
        if method=="critical":
            return -rank(n)
        return -sum(n in deps for deps in graph.values()),costs[n]
    return sorted(names,key=key)


def forecast(graph,costs,slots):
    metrics={k:simulate(graph,costs,slots,k) for k in METHODS[QUEUE][:-1]}
    return best(QUEUE,metrics)


def simulate(graph,costs,slots,method,*,estimates=None):
    ranking = costs if estimates is None else estimates
    now=0
    started=set()
    done={}
    running={}
    while len(done)<len(graph):
        free=[k for k,deps in graph.items() if k not in started and all(d in done for d in deps)]
        for k in order(free,graph,ranking,method)[:slots-len(running)]:
            started.add(k)
            running[k]=now+costs[k]
        if not running:
            raise ValueError("dependency cycle")
        now=min(running.values())
        for k in list(running):
            if running[k]==now:
                done[k]=running.pop(k)
    return now,sum(done.values())


def _rounded_fit(xs, offsets, fps):
    """Intersection of slopes consistent with rounding the motion to 1 ms."""
    lo,hi=-float("inf"),float("inf")
    interval=fps/1000
    for i,x in enumerate(xs):
        for j in range(i):
            dy=offsets[i]-offsets[j]
            dx=x-xs[j]
            lo=max(lo,(dy-interval)/dx)
            hi=min(hi,(dy+interval)/dx)
            if lo>hi+1e-10:
                return None
    return lo,hi


def _constant_clips(speech, motion, edges, rounded, one_bad):
    """Check all clips together, allowing at most one displaced marker in total."""
    def fits(values):
        low, high = values[0][0], values[-1][0]
        if not rounded:
            return high-low < 1e-8
        if high-low < 1-1e-8:
            return True
        if high-low > 1+1e-8:
            return False
        # The endpoints share just one half-millisecond tie. For round
        # to nearest even, the two extrema must both land on even ticks.
        return all(y%2==0 for offset,y in values
                   if abs(offset-low)<1e-8 or abs(offset-high)<1e-8)

    for a,b in zip(edges,edges[1:]):
        values=[]
        for i in range(a,b):
            y=motion[i]
            if rounded and y!=round(y):
                if not one_bad:
                    return False
                one_bad=False
            else:
                values.append((y-speech[i],y))
        values.sort()
        if not values or fits(values):
            continue
        # Equal offsets can have different parity at a half-tick.
        # Removing only the first or last item misses an odd timestamp
        # inside a block of equal extrema. At most 200 samples overall.
        if not one_bad or not any(fits(values[:i]+values[i+1:]) for i in range(len(values))):
            return False
        one_bad=False
    return True


def drift(speech,motion,fps,method,*,observation=None,allow_bad_marker=False):
    """Estimate change over the entire span in units of nominal frame intervals."""
    if (method not in METHODS[SYNC] or type(fps) not in (int,float) or not 1<=fps<=240
        or len(speech)!=len(motion) or not 9<=len(speech)<=200
        or any(not all(type(x) in (int,float) and isfinite(x) and 0<=x<=86400000 for x in seq)
               or any(b-a<1 for a,b in zip(seq,seq[1:])) for seq in (speech,motion))):
        raise ValueError("invalid markers")
    offsets=[(b-a)*fps/1000 for a,b in zip(speech,motion)]
    xs=[(t-speech[0])/(speech[-1]-speech[0]) for t in speech]
    n=len(xs)
    if method=="endpoints":
        return offsets[-1]-offsets[0]
    if method=="thirds":
        k=n//3
        return (median(offsets[-k:])-median(offsets[:k]))/(median(xs[-k:])-median(xs[:k]))
    # Do not infer motion across a long unobserved edit. Require the
    # fitted line to explain changes inside the observed segments too.
    intervals=[b-a for a,b in zip(speech,speech[1:])]
    gap_limit=3*median(intervals)
    cuts=[i for i,dt in enumerate(intervals,1) if dt>gap_limit]
    slope=median((offsets[j]-offsets[i])/(xs[j]-xs[i])
                 for i in range(n) for j in range(i+1,n) if xs[j]-xs[i]>=.15)
    if cuts and abs(slope)>.5:
        # Each observed clip can have its own constant offset. Combining
        # clips across a second edit can make a staircase look linear.
        edges=[0,*cuts,n]
        groups=[offsets[a:b] for a,b in zip(edges,edges[1:])]
        fractions=[i for i,v in enumerate(motion) if v!=round(v)]
        if len(fractions)<=1:
            # One displaced marker may have a fractional timestamp even
            # when all the other samples came from a millisecond clock.
            # Exclude it only if the residual independently identifies it.
            bounds=None if fractions else _rounded_fit(xs,offsets,fps)
            discarded=False
            if not bounds:
                # A single large marker error must not erase the evidence
                # on both clips. Discard only an isolated extreme residual.
                shifts=[y-slope*x for x,y in zip(xs,offsets)]
                center=median(shifts)
                errors=sorted((abs(z-center),i) for i,z in enumerate(shifts))
                worst,k=errors[-1]
                # Do not discard the only observation of a clip. A fractional
                # candidate must also be the largest independent residual.
                keep_clip=any(a<=k<b and b-a>=2 for a,b in zip(edges,edges[1:]))
                isolated=fractions==[k] if fractions else worst>2*errors[-2][0]
                if keep_clip and isolated and worst>max(1.5*fps/1000,.25):
                    filtered=offsets[:k]+offsets[k+1:]
                    bounds=_rounded_fit(xs[:k]+xs[k+1:],filtered,fps)
                    discarded=True
            if bounds:
                # The competing step fit may place the error elsewhere.
                if _constant_clips(speech,motion,edges,True,
                                   allow_bad_marker or discarded or len(cuts)>1):
                    # The data do not determine a unique explanation.
                    if observation is not None:
                        observation.update(ambiguous=True,bounds=bounds)
                    return 0.
                if bounds[0]>.5 or bounds[1]<-.5:
                    return max(bounds[0],min(slope,bounds[1]))
        # If both explanations fit the observed clips, the unobserved
        # intervals cannot be used to infer progressive movement.
        if _constant_clips(speech,motion,edges,len(fractions)<=1,True):
            return 0.
        jumps=[]
        for group in groups:
            level=median(group)
            jumps.extend(abs(v-level) for v in group)
        line=[y-slope*x for x,y in zip(xs,offsets)]
        center=median(line)
        if sum(sorted(jumps)[:-1])+1e-8 < sum(sorted(abs(v-center) for v in line)[:-1]):
            return 0.
    intercept=median(y-slope*x for x,y in zip(xs,offsets))
    residual=median(abs(y-intercept-slope*x) for x,y in zip(xs,offsets))
    return slope if residual<=.095 else 0.


def samples(split):
    rng=Random(251+split)
    for fps,kind,sign in product((24,25,30,50,60,24000/1001,30000/1001,60000/1001),
                                ("flat","step","spike","linear","linear_spike","noise"),(-1,1)):
        n=(13,17,23)[split%3]
        speech=[round(200*(i+1)+rng.uniform(-30,30)) for i in range(n)]
        offset=rng.uniform(-1.5,1.5)
        truth=kind.startswith("linear")
        spike=rng.choice((0,n//2,n-1))
        amplitude=sign*rng.uniform(.72,1.6)
        motion=[]
        for i,t in enumerate(speech):
            x=(t-speech[0])/(speech[-1]-speech[0])
            y=offset+rng.uniform(-.04,.04)
            if truth:
                y+=amplitude*x
            if kind=="step" and i>=n//2:
                y+=amplitude
            if kind.endswith("spike") and i==spike:
                y+=sign*1.2
            if kind=="noise":
                y+=rng.uniform(-.18,.18)
            motion.append(round(t+y*1000/fps))
        yield speech,motion,fps,truth


@lru_cache(maxsize=24)
def score(area,method,split):
    if area not in GOALS or method not in METHODS[area] or not 0<=split<=7:
        raise ValueError
    if area==SYNC:
        fp=fn=0
        for speech,motion,rate,truth in samples(split):
            result=abs(drift(speech,motion,rate,method))>.5
            fp+=result and not truth
            fn+=truth and not result
        return fp,fn
    rng=Random(109+split)
    error=Random(1357+split)
    wall=completion=0
    for i in range(48):
        graph={j:tuple(k for k in range(j) if rng.random()<.09) for j in range(14)}
        costs={j:rng.choice((1,2,4,30,60)) for j in graph}
        predicted={j:max(1,round(v*error.uniform(.85,1.15))) for j,v in costs.items()}
        policy=forecast(graph,predicted,2+i%5) if method=="forecast" else method
        elapsed,total=simulate(graph,costs,2+i%5,policy,estimates=predicted)
        wall+=elapsed
        completion+=total
    return wall,completion


def best(area,rows):
    first=METHODS[area][0]
    eligible=[k for k in rows if all(x<=y for x,y in zip(rows[k],rows[first]))]
    return min(eligible,key=lambda k:sum(rows[k]))


def validate(area,method):
    """Never promote a trade-off or fit on the reserved evaluation sets."""
    first=METHODS[area][0]
    rows=[]
    for split in (5,6,7):
        before=score(area,first,split)
        after=score(area,method,split)
        rows.append((before,after))
    accepted=all(sum(y)<sum(x) and all(b<=a for a,b in zip(x,y)) for x,y in rows)
    return dict(accepted=accepted,method=method,checks=(96 if area==SYNC else 48)*len(rows),
                before=[sum(x[i] for x,y in rows) for i in range(2)],
                after=[sum(y[i] for x,y in rows) for i in range(2)])
