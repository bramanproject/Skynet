"""Compare corresponding speech and motion markers against a constant-rate frame timeline."""
import math
from statistics import median


def _rounded_rate_error(frames, missed, step, regular):
    """Check individual runs and the clock spanning unambiguous frame losses."""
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

    # One edit between two good clips can resemble a unique number of
    # lost frames. Require confirmation across a different set of gaps.
    # A bad uninterrupted run has already failed the first pass.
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
        if fewest == most:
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
