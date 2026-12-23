"""Compare corresponding speech and motion markers against a constant-rate frame timeline."""
import math
from statistics import median


def _rounded_rate_error(frames, missed, step, regular):
    """Check individual runs and the clock spanning unambiguous frame losses."""
    # A clock reconstructed across an edit can look unique even when
    # the endpoints belong to different sources. Only bridge short losses
    # (one or two frames). Estimate each segment independently.
    start, lost = 0, []
    limit = 3 * (min(regular) + 1) + 1
    for i in missed:
        if frames[i] - frames[i - 1] > limit:
            if _segment_error(frames[start:i], lost, step):
                return True
            start, lost = i, []
        else:
            lost.append(i - start)
    return _segment_error(frames[start:], lost, step)


def _segment_error(frames, missed, step):
    lost = set(missed)
    regular = [b - a for i, (a, b) in enumerate(zip(frames, frames[1:]), 1) if i not in lost]
    if not regular:
        return False

    def outside(elapsed, ticks):
        expected = ticks * step
        # Both endpoints together contribute at most one millisecond.
        return abs(elapsed - expected) > expected * 0.02 + 1

    # Each uninterrupted run bounds the actual period independently of
    # the nominal fps. Use their intersection to count missing frames.
    low, high = max(regular) - 1, min(regular) + 1
    stops = [*missed, len(frames)]
    start = 0
    for stop in stops:
        length = stop - start - 1
        if length:
            span = frames[stop - 1] - frames[start]
            if outside(span, length):
                return True
            low = max(low, (span - 1) / length)
            high = min(high, (span + 1) / length)
        start = stop
    if low <= 0 or low > high:
        return False

    # Repeated losses at high FPS can be ambiguous individually.
    # Require at least two losses and a single clock matching every
    # timestamp to within the combined rounding error of the endpoints.
    if len(missed) >= 2:
        period = sum(regular) / len(regular)
        counts = [round((frames[k]-frames[k-1])/period) for k in missed]
        if all(n in (2,3) for n in counts):
            ticks = len(regular) + sum(counts)
            span = frames[-1]-frames[0]
            fitted = span/ticks
            if low <= fitted <= high and outside(span,ticks):
                increments = dict(zip(missed,counts))
                position = 0
                for i,t in enumerate(frames[1:],1):
                    position += increments.get(i,1)
                    if abs(t-frames[0]-position*fitted) > 1+1e-8:
                        break
                else:
                    return True

    # One cut is not independent evidence of a wrong clock.
    suspect = False
    start = anchor = ticks = 0
    for stop in stops:
        ticks += stop - start - 1
        if outside(frames[stop - 1] - frames[anchor], ticks):
            if suspect:
                return True
            suspect = True
            anchor, ticks = start, stop - start - 1
        if stop == len(frames):
            break
        gap = frames[stop] - frames[stop - 1]
        # A cut or ambiguous gap starts a new clock. Never let a long
        # discontinuity dominate the rate estimate.
        fewest = max(2, math.ceil((gap - 1) / high))
        most = math.floor((gap + 1) / low)
        if fewest == most and most <= 3:
            ticks += fewest
        else:
            anchor, ticks = stop, 0
            suspect = False
        start = stop
    return False


def measure(frames, speech, motion, fps):
    """Inputs in milliseconds, paired events in chronological order, nominal fps."""
    def valid(track):
        return (all(type(v) in (float, int) and math.isfinite(v) for v in track)
                and all(a < b for a, b in zip(track, track[1:])))

    if (type(fps) not in (int, float) or not 1 <= fps <= 240 or len(frames) < 4
            or not speech or len(speech) != len(motion)
            or not all(valid(track) for track in (frames, speech, motion))):
        raise ValueError("Invalid timeline or unmatched markers")
    step = 1000 / fps
    gaps = [b-a for a,b in zip(frames,frames[1:])]
    cadence = median(gaps)
    # A loss every third frame can leave one more double interval than
    # single intervals. Require two concentrated populations near 1x and
    # 2x before moving the estimate away from the median.
    if len(gaps) >= 8:
        lower = sorted(gaps)[len(gaps)//4]
        # A long cut must not move the median to the second population.
        singles = sum(abs(g - lower) <= 1 for g in gaps)
        multiples = sum(min(abs(g - 2*lower), abs(g - 3*lower)) <= 2 for g in gaps)
        if (cadence >= 1.5*lower and singles >= len(gaps)//4
                and multiples >= len(gaps)//4 and singles + multiples >= len(gaps)*.9):
            cadence = lower
    missed = [i+1 for i,gap in enumerate(gaps) if gap > cadence*1.5]
    wrong_rate = abs(cadence - step) > step * 0.02
    # Millisecond rounding can make the median period 8 ms at 120 fps.
    # Retain the robust median for irregular or sub-millisecond intervals.
    regular = [gap for gap in gaps if gap <= cadence * 1.5]
    if (all(gap % 1 == 0 for gap in regular)
            and max(regular) - min(regular) <= 1):
        wrong_rate = _rounded_rate_error(frames, missed, step, regular)
    offsets = [m-s for s,m in zip(speech,motion)]
    return dict(offset_ms=median(offsets), shifted=any(abs(d)>step/2 for d in offsets),
                gaps=missed, wrong_rate=wrong_rate)


def self_check():
    frames = list(range(0,1000,40))
    speech = [80,400,720]
    cases = [(frames,speech,25), (frames,[160,480,800],25),
             (frames[:8]+frames[9:],speech,25), (frames,speech,30)]
    outcomes = [measure(track,speech,motion,rate) for track,motion,rate in cases]
    return ([(r["shifted"],r["gaps"],r["wrong_rate"]) for r in outcomes] ==
            [(False,[],False),(True,[],False),(False,[8],False),(False,[],True)]
            and outcomes[1]["offset_ms"] == 80)
