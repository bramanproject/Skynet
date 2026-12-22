"""Audit 64. Offline assessment of a CRM candidate, without actions or storage."""
import re
from math import sqrt


# Pilot display rule, not evidence that a specific bid will win.
MIN_CASES = 20


def _valid_key(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def _skills(value):
    return isinstance(value, (set, frozenset)) and all(
        isinstance(item, str) and item.strip() for item in value
    )


def _fit(required, demonstrated, minutes, available):
    if not (_skills(required) and required and _skills(demonstrated)
            and type(minutes) is int and minutes > 0
            and type(available) is int and available >= 0):
        return "unknown"
    if not required <= demonstrated:
        return "missing_skill"
    return "feasible" if minutes <= available else "short_time"


def _interval(rate, total):
    """95% Wilson score interval for the observed cohort proportion."""
    z = 1.96
    scale = 1 + z*z / total
    center = rate + z*z / (2*total)
    margin = z * sqrt((rate*(1-rate) + z*z / (4*total)) / total)
    lower = 0.0 if rate == 0 else (center-margin)/scale
    upper = 1.0 if rate == 1 else (center+margin)/scale
    return lower, upper


def assess(*, card, source, required, demonstrated, minutes, available, history, as_of):
    """Use one fresh source from opportunity_book.project and past closed bids.

    Caller supplies a snapshot at as_of (integer UTC seconds), verified skill
    codes, effort and free time before the deadline. History contains anonymous
    final outcomes, never votes. The rate describes closed bids only.
    """
    report = dict(fit="unavailable", sample=0, observed_rate=None, interval=None)
    if not isinstance(card, dict) or card.get("state") != "candidate":
        return report
    key, topic, sources = card.get("key"), card.get("topic"), card.get("sources")
    if not (_valid_key(key) and isinstance(topic, str) and topic.strip()
            and isinstance(source, str) and source.strip()
            and isinstance(sources, dict) and sources.get(source) == "fresh"):
        return report
    report["fit"] = _fit(required, demonstrated, minutes, available)
    if type(as_of) is not int or as_of <= 0:
        return report

    outcomes = {}
    for row in history:
        if not isinstance(row, dict):
            continue
        other, closed, result = row.get("key"), row.get("closed"), row.get("result")
        if (_valid_key(other) and other != key and type(closed) is int and 0 < closed < as_of
                and row.get("topic") == topic and row.get("source") == source
                and result in ("won", "lost")):
            outcomes.setdefault(other, set()).add(result)
    resolved = [values for values in outcomes.values() if len(values) == 1]
    total = report["sample"] = len(resolved)
    if total >= MIN_CASES:
        rate = sum("won" in values for values in resolved) / total
        report.update(observed_rate=rate, interval=_interval(rate, total))
    return report
