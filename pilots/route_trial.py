"""Audit 17. Compare fictional slots offline. No credentials, dispatch or permissions."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Task:
    level: int
    prompt: int
    reply: int


@dataclass(frozen=True)
class Profile:
    slot: int
    available: bool
    level: int
    window: int
    max_reply: int
    input_rate: int
    output_rate: int


@dataclass(frozen=True)
class Comparison:
    slot: int | None
    units: int | None
    reasons: tuple


def _integer(value, minimum=1):
    return type(value) is int and value >= minimum


def _units(tokens, rate):
    return (tokens * rate + 999) // 1000


def compare(task, profiles, allowance):
    """Rank by simulated worst-case cost, sufficient level and stable numeric ID.

    Caller supplies the required level and token estimates, never prompt contents.
    Rates are fictional units per thousand tokens, rounded up separately for
    input and reserved output. Reasons describe ineligible slots only.
    """
    if (type(task) is not Task or not _integer(allowance, 0)
            or not all(_integer(v) for v in (task.level, task.prompt, task.reply))):
        raise ValueError("Invalid trial")

    seen, reasons, eligible = set(), [], []
    for p in profiles:
        if (type(p) is not Profile or type(p.available) is not bool
                or not all(_integer(v) for v in (p.slot, p.window, p.max_reply, p.level))
                or not _integer(p.input_rate, 0) or not _integer(p.output_rate, 0)
                or p.slot in seen):
            raise ValueError("Invalid or ambiguous trial profile")
        seen.add(p.slot)
        cost = _units(task.prompt, p.input_rate) + _units(task.reply, p.output_rate)
        if not p.available:
            reason = "offline"
        elif p.level < task.level:
            reason = "complexity"
        elif p.max_reply < task.reply:
            reason = "reply"
        elif p.window < task.prompt + task.reply:
            reason = "context"
        elif cost > allowance:
            reason = "cost"
        else:
            eligible.append((cost, p.level, p.slot))
            continue
        reasons.append((p.slot, reason))

    rejected = tuple(sorted(reasons))
    if not eligible:
        return Comparison(None, None, rejected)
    cost, _, slot = min(eligible)
    return Comparison(slot, cost, rejected)
