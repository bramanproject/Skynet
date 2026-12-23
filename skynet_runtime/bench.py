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


def _clock_ticks(speech,motion):
    """Infer a common decimal tick, allowing one independently displaced mark.

    Keep original milliseconds for interval and frame calculations. Integer
    ticks are only used to check rounding ties and competing clip offsets.
    """
    for digits in range(9):
        off=[i for i,y in enumerate(motion) if round(y,digits)!=y]
        if len(off)<=1:
            scale=10**digits
            if scale==1:
                return scale,speech,motion,off
            base=speech[0]
            # Subtract an even integer so parity at a half-tick is preserved.
            origin=2*round(base*scale/2)
            x=[round(t*scale)-origin if round(t,digits)==t else t*scale-origin for t in speech]
            y=[round(t*scale)-origin if i not in off else t*scale-origin for i,t in enumerate(motion)]
            return scale,x,y,off
    return 1,speech,motion,off


def _tick(value):
    for digits in range(9):
        if round(value,digits)==value:
            return 10**(-digits)
    return 0.


def _rounded_fit(xs, offsets, fps, *, errors=None, exclude=None, extremes=None):
    """Bound a linear change with rounding on both time axes."""
    lo,hi=-float("inf"),float("inf")
    interval=fps/1000
    dx_error=0.
    left=right=()
    for i,x in enumerate(xs):
        if i==exclude:
            continue
        for j in range(i):
            if j==exclude:
                continue
            if errors is not None:
                dx_error=errors[i][0]+errors[j][0]
                interval=errors[i][1]+errors[j][1]
            dy=offsets[i]-offsets[j]
            dx=x-xs[j]
            # The true speech separation can be one speech tick longer
            # or shorter. The offsets already subtract the observed speech.
            low=(dy-interval)/(dx+dx_error)
            high=(dy+interval)/(dx-dx_error) if dx>dx_error+1e-14 else float("inf")
            if low>lo:
                lo=low
                left=(i,j)
            if high<hi:
                hi=high
                right=(i,j)
            if lo>hi+1e-8:
                if extremes is not None:
                    extremes.update(left,right)
                return None
    if extremes is not None:
        extremes.update(left,right)
    return lo,hi


def _clock_range(xs, offsets, fps, fractions, one_bad,errors=None):
    """Allow one bad reading without trying all n subsets of n-1 markers."""
    if fractions:
        if len(fractions)==1:
            return _rounded_fit(xs,offsets,fps,errors=errors,exclude=fractions[0])
        return None
    candidates=set()
    bounds=_rounded_fit(xs,offsets,fps,errors=errors,extremes=candidates)
    if not one_bad:
        return bounds
    # Deleting a point can only widen a bound if that point sets it.
    # An empty interval likewise needs one of the conflicting endpoints.
    for i in candidates:
        other=_rounded_fit(xs,offsets,fps,errors=errors,exclude=i)
        if other:
            bounds=(min(bounds[0],other[0]),max(bounds[1],other[1])) if bounds else other
    return bounds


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


def _single_edit(speech,motion,rounded):
    """A hard cut can change the offset without leaving a gap in speech."""
    # Require at least three observations on each side. The entire series
    # shares one error allowance, not a fresh allowance for each clip.
    n=len(motion)
    return any(_constant_clips(speech,motion,[0,i,n],rounded,True)
               for i in range(3,n-2))


def _fits_segments(boxes,edges,one_bad):
    """Can each clip have a fixed offset, with one exclusion in total?"""
    for a,b in zip(edges,edges[1:]):
        left=max(range(a,b),key=lambda j:boxes[j][0])
        right=min(range(a,b),key=lambda j:boxes[j][1])
        if boxes[left][0]<=boxes[right][1]:
            continue
        if not one_bad:
            return False
        # Removing any other point leaves the same conflicting pair.
        if not any(max(boxes[j][0] for j in range(a,b) if j!=bad)<=
                   min(boxes[j][1] for j in range(a,b) if j!=bad)
                   for bad in (left,right)):
            return False
        one_bad=False
    return True


def _measured_change(speech,motion,fps,xs,offsets,slope,edges,one_bad,observation):
    """Do not infer a shared tick from the most precise mark in a track."""
    span=speech[-1]-speech[0]
    errors=[]
    for a,b in zip(speech,motion):
        # Half of each individual tick, plus tolerance for float conversion.
        sx=_tick(a)/2+1e-8
        sy=_tick(b)/2+1e-8
        errors.append((sx/span,(sx+sy)*fps/1000))
    limits=_clock_range(xs,offsets,fps,[],one_bad,errors)
    if limits:
        lo,hi=limits
        width=errors[0][0]+errors[-1][0]
        lo,hi=lo-abs(lo)*width,hi+abs(hi)*width
        if one_bad:
            # One bad speech endpoint changes the measured duration even
            # after excluding that sample from the slope estimate. In this
            # case the motion duration is intact. For slope r over span S,
            # the equivalent change is r * M / (S + 1000*r/fps). This is
            # monotone in r for positive clock rates. Cover either clock.
            duration=motion[-1]-motion[0]
            error=(_tick(motion[0])+_tick(motion[-1]))/2+2e-8
            low,high=limits
            if span+low*1000/fps<=0:
                lo=-float("inf")
            else:
                value=low/(span+low*1000/fps)
                lo=min(lo,value*duration-abs(value)*error)
            if span+high*1000/fps<=0:
                hi=float("inf")
            else:
                value=high/(span+high*1000/fps)
                hi=max(hi,value*duration+abs(value)*error)
        # A slope can be certain in sign and classification even when its
        # magnitude varies with the choice of which endpoint is trusted.
        if observation is not None:
            observation["drift_range"]=(min(lo,hi)-1e-8,max(lo,hi)+1e-8)
        if -.5+1e-8<lo<=hi<.5-1e-8:
            return max(lo,min(slope,hi))
    boxes=[(y-e,y+e) for y,(_,e) in zip(offsets,errors)]
    n=len(xs)
    if len(edges)>2:
        edit=_fits_segments(boxes,edges,one_bad)
    else:
        edit=any(_fits_segments(boxes,(0,i,n),one_bad) for i in range(3,n-2))
    if not limits and edit:
        return 0.
    if limits and not edit and (lo>.5+1e-8 or hi<-.5-1e-8):
        return max(lo,min(slope,hi))
    # No supported trend, or multiple explanations. Never turn a failed
    # fit into a definite answer by falling back to an unbounded estimate.
    if observation is not None:
        observation.update(ambiguous=True,bounds=limits)
    return 0.


def drift(speech,motion,fps,method,*,observation=None,allow_bad_marker=False,rounded_speech=None):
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
    edges=[0,*cuts,n]
    # Synthetic reference lattices have exact positions. The owner
    # interface always opts in even if a rounded track looks regular.
    if rounded_speech is None:
        steps=[d for d in intervals if d<=gap_limit]
        rounded_speech=allow_bad_marker and max(steps)-min(steps)>1e-8
    if rounded_speech:
        return _measured_change(speech,motion,fps,xs,offsets,slope,edges,allow_bad_marker,observation)
    scale,speech_ticks,motion_ticks,fractions=_clock_ticks(speech,motion)
    width=fps/scale
    bounds=_clock_range(xs,offsets,width,fractions,allow_bad_marker)
    discarded=bool(fractions)
    if bounds is None and not fractions and not allow_bad_marker and cuts:
        # Even with a clean clock, one extreme, isolated misread may hide
        # otherwise consistent evidence. Keep every observed clip.
        shifts=[y-slope*x for x,y in zip(xs,offsets)]
        center=median(shifts)
        errors=sorted((abs(z-center),i) for i,z in enumerate(shifts))
        worst,k=errors[-1]
        keep_clip=any(a<=k<b and b-a>=2 for a,b in zip(edges,edges[1:]))
        if keep_clip and worst>max(2*errors[-2][0],1.5*fps/(1000*scale),.25):
            bounds=_rounded_fit(xs,offsets,width,exclude=k)
            discarded=True
    if bounds:
        lo,hi=bounds
        # The median alone can cross the threshold in either direction.
        # Check the whole interval, even without edits or an apparent alarm.
        uncertain=any(lo-1e-8<=limit<=hi+1e-8 for limit in (-.5,.5))
        if not uncertain and (lo>.5 or hi<-.5):
            if cuts:
                uncertain=_constant_clips(speech_ticks,motion_ticks,edges,True,
                                          allow_bad_marker or discarded or len(cuts)>1)
            elif allow_bad_marker:
                uncertain=_single_edit(speech_ticks,motion_ticks,True)
        if uncertain:
            if observation is not None:
                observation.update(ambiguous=True,bounds=bounds)
            return 0.
        return max(lo,min(slope,hi))
    if abs(abs(slope)-.5)<1e-8:
        slope=.5 if slope>0 else -.5
    if not cuts and abs(slope)>.5 and _single_edit(speech_ticks,motion_ticks,len(fractions)<=1):
        return 0.
    if cuts and abs(slope)>.5:
        groups=[offsets[a:b] for a,b in zip(edges,edges[1:])]
        # If both explanations fit the observed clips, the unobserved
        # intervals cannot be used to infer progressive movement.
        if _constant_clips(speech_ticks,motion_ticks,edges,len(fractions)<=1,True):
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
