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
    missed = [i+1 for i,gap in enumerate(gaps) if gap > cadence*1.5]
    offsets = [m-s for s,m in zip(speech,motion)]
    return dict(offset_ms=median(offsets), shifted=any(abs(d)>step/2 for d in offsets),
                gaps=missed, wrong_rate=abs(cadence-step)>step*0.02)


def self_check():
    frames = list(range(0,1000,40))
    speech = [80,400,720]
    cases = [(frames,speech,25), (frames,[160,480,800],25),
             (frames[:8]+frames[9:],speech,25), (frames,speech,30)]
    outcomes = [measure(track,speech,motion,rate) for track,motion,rate in cases]
    return ([(r["shifted"],r["gaps"],r["wrong_rate"]) for r in outcomes] ==
            [(False,[],False),(True,[],False),(False,[8],False),(False,[],True)]
            and outcomes[1]["offset_ms"] == 80)
