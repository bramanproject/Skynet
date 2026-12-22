"""Offline comparison of marker precision on synthetic two-clip timelines."""
from random import Random

from pilots.drift_detector import inspect_markers


def _cases(seed):
    rng = Random(seed)
    for i in range(64):
        fps = rng.choice((120, 144, 180, 240))
        cut = rng.randrange(5, 16)
        n = cut + rng.randrange(5, 16)
        pause = rng.randrange(20, 61) * 100
        phase = rng.uniform(-1, 1)
        frame = rng.choice((-1, 1)) * 1000 / fps
        speech = [1000 + j * 100 + pause * (j >= cut) + rng.uniform(-.49, .49)
                  for j in range(n)]
        span = speech[-1] - speech[0]
        bad = rng.randrange(n) if i % 2 else None
        for progressive in (False, True):
            motion = []
            for j, t in enumerate(speech):
                change = (t - speech[0]) / span if progressive else int(j >= cut)
                # Re-reading a misplaced marker more accurately cannot fix its identity.
                motion.append(t + frame * (phase + change + int(j == bad)))
            yield fps, cut, speech, motion, progressive


def _classify(fps, speech, motion, selected):
    def read(track):
        return [round(t, 4) if j in selected else round(t) for j, t in enumerate(track)]

    return inspect_markers(read(speech), read(motion), fps, allow_bad_marker=True,
                           rounded_speech=True)["progressive"]


def compare_precision(seed):
    """Compare two retry budgets on the same initially inconclusive examples."""
    scores = {name: dict(correct=0, wrong=0, unknown=0, pairs=0)
              for name in ("rounded", "selective", "full", "staged")}
    for fps, cut, speech, motion, expected in _cases(seed):
        n = len(speech)
        baseline = _classify(fps, speech, motion, ())
        partial = full = baseline
        if baseline is None:
            # One interior pair on either side of the known pause. Select
            # before looking at precise timestamps or the expected class.
            partial = _classify(fps, speech, motion, (cut - 2, cut + 1))
            full = _classify(fps, speech, motion, range(n))
            scores["selective"]["pairs"] += 2
            scores["full"]["pairs"] += n
            # Reuse the two readings if more evidence is needed.
            scores["staged"]["pairs"] += n if partial is None else 2
        staged = full if partial is None else partial
        for name, result in (("rounded", baseline), ("selective", partial),
                             ("full", full), ("staged", staged)):
            key = "unknown" if result is None else "correct" if result == expected else "wrong"
            scores[name][key] += 1
    return scores
