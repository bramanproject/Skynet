"""Audit 61/69. Elapsed delivery stages for frozen synthetic CRM journals."""
from .deal_history import _timeline, trace


_STAGES = {"won": "before_start", "started": "initial", "delivered": "review",
           "revision": "revision", "accepted": "accepted"}


def measure(card, source, events, *, as_of):
    """Count UTC seconds in each state, not billable hours or proof of quality.

    Use the same exclusive cutoff, deduplication and transition checks as trace.
    A payment event never closes a review or restarts its clock.
    """
    snapshot = trace(card, source, events, as_of=as_of)
    if snapshot["bid"] != "won":
        return None

    elapsed = dict(before_start=0, initial=0, review=0, revision=0)
    stage = None
    since = None
    deliveries = revisions = 0
    for at, name in _timeline(card["key"], events, as_of):
        if name not in _STAGES:
            continue
        if stage is not None:
            elapsed[stage] += at - since
        stage, since = _STAGES[name], at
        deliveries += name == "delivered"
        revisions += name == "revision"
        if stage == "accepted":
            break
    age = None if stage == "accepted" else as_of - since
    if age is not None:
        elapsed[stage] += age
    return dict(stage=stage, age=age, seconds=elapsed,
                deliveries=deliveries, revisions=revisions)


def pending_reviews(entries, *, as_of):
    """Rank current handoffs by wait since the last delivery, longest first.

    Accept one (card, source, journal) triple per opportunity. Only one-based
    input positions, elapsed seconds and handoff numbers leave this function.
    """
    if (type(entries) not in (list, tuple) or len(entries) > 100
            or type(as_of) is not int or as_of <= 0):
        raise ValueError("Invalid snapshot")
    seen = set()
    result = []
    for position, entry in enumerate(entries, 1):
        if type(entry) not in (tuple, list) or len(entry) != 3:
            raise ValueError("Expected one opportunity")
        card, source, events = entry
        row = measure(card, source, events, as_of=as_of)
        if card["key"] in seen:
            raise ValueError("Repeated opportunity")
        seen.add(card["key"])
        if row and row["stage"] == "review":
            result.append((position, row["age"], row["deliveries"]))
    return tuple(sorted(result, key=lambda item: -item[1]))
