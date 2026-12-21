"""Compare corresponding speech and motion markers against a constant-rate frame timeline."""
import math
from statistics import median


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
        if (cadence > 1.5*lower and
                all(abs(g-lower) <= 1 or abs(g-2*lower) <= 2 for g in gaps)):
            cadence = lower
    missed = [i+1 for i,gap in enumerate(gaps) if gap > cadence*1.5]
    wrong_rate = abs(cadence - step) > step * 0.02
    # Millisecond rounding can make the median period 8 ms at 120 fps.
    # Check elapsed time on each uninterrupted run instead. Rounding its
    # two endpoints can change the span by at most one millisecond total.
    # Retain the robust median for irregular or sub-millisecond intervals.
    regular = [gap for gap in gaps if gap <= cadence * 1.5]
    if (all(gap % 1 == 0 for gap in regular)
            and max(regular) - min(regular) <= 1):
        # Multiple short runs can each hide a mismatch in their endpoint
        # uncertainty. Recover the number of periods across integral gaps
        # from the observed rate, independently of the claimed FPS.
        observed = sum(regular) / len(regular)
        periods = [max(1, round(gap / observed)) for gap in gaps]
        sum_periods = sum(periods)
        expected_total = sum_periods * step
        fitted = (frames[-1] - frames[0]) / sum_periods
        consistent = all(abs(gap - count * fitted) <= 1 + count / sum_periods + 1e-7
                         for gap, count in zip(gaps, periods))
        wrong_rate = (consistent and abs(frames[-1] - frames[0] - expected_total)
                      > expected_total * .02 + 1)
        start = 0
        for stop in [*missed, len(frames)]:
            if stop - start > 1:
                expected = (stop - start - 1) * step
                elapsed = frames[stop - 1] - frames[start]
                if abs(elapsed - expected) > expected * 0.02 + 1:
                    wrong_rate = True
                    break
            start = stop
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
