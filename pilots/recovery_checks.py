"""Generate recovery cases from an independent contract, with no live side effects."""
from dataclasses import dataclass
from itertools import product


@dataclass(frozen=True)
class Case:
    signal: str
    elapsed: int
    paused: bool
    busy: bool
    ci: str
    expected: str


def cases(lease):
    if type(lease) is not int or lease < 1:
        raise ValueError("Invalid lease")
    for signal, elapsed, paused, busy, ci in product(
            ("resume", "accepted", "duplicate"), (lease-1, lease, lease+1),
            (False, True), (False, True),
            ("same", "absent", "pending", "failed", "other_run", "other_head")):
        expected = "reject"
        if paused:
            expected = "stop"
        elif busy:
            expected = "wait"
        elif ci == "same":
            if signal == "accepted":
                expected = "ready"
            elif signal == "resume" and elapsed >= lease:
                expected = "review"
        yield Case(signal, elapsed, paused, busy, ci, expected)
