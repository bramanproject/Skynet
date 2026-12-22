"""Audit supplied project-feed snapshots in memory. Never fetch or persist listings."""
from .ideas import PROJECT_FEEDS
from .source_audit import classify, validated_losses


DAY = 86400


def _reading(row, at, stamp):
    result = dict(at=at, state="incomplete")
    if row.get("status") == "ok" and not row.get("blocked"):
        # A failed or pending attempt can still carry an earlier success.
        if type(row.get("success")) is not int or row["success"] != at:
            return result
        signals = row.get("signals")
        if not isinstance(row.get("stats"), dict) or not isinstance(signals, list):
            return result
        if any(not isinstance(s, (tuple, list)) or len(s) != 3 or type(s[1]) is not int
               for s in signals):
            return result
    reason = classify(row, stamp)
    result["state"] = reason
    if reason in ("empty", "stale", "excluded", "expired", "ready"):
        excluded = row["stats"]["fresh"] - len(row["signals"])
        expired = sum(s[1] <= stamp for s in row["signals"])
        counts = validated_losses(row["stats"], excluded)
        result.update(active=len(row["signals"]) - expired, expired=expired,
                      excluded=excluded, losses=dict(counts) if counts or not excluded else None)
    return result


def _latest(previous, reading):
    if not previous or reading["at"] > previous["at"]:
        return reading
    if reading["at"] == previous["at"] and reading != previous:
        return dict(at=reading["at"], state="incomplete")
    return previous


def summarize(histories, stamp, *, days=7):
    """Last settled attempt per UTC day plus the latest status as of stamp.

    Each feed maps to an iterable of market states. A running attempt affects
    current status only. Counts describe one snapshot, never a sum of leads.
    """
    if type(days) is not int or not 1 <= days <= 31 or type(stamp) is not int:
        raise ValueError("Invalid history window")
    first = (stamp // DAY - days + 1) * DAY
    report = {}
    for feed in sorted(PROJECT_FEEDS.intersection(histories)):
        daily = [None] * days
        current = None
        running = None
        for row in histories[feed]:
            if not isinstance(row, dict):
                continue
            at = row.get("attempt")
            if type(at) is not int or not first <= at <= stamp:
                continue
            if row.get("status") == "running":
                if type(row.get("due")) is int:
                    running = _latest(running, _reading(row, at, stamp))
                else:
                    running = _latest(running, dict(at=at, state="incomplete"))
                continue
            index = (at - first) // DAY
            daily[index] = _latest(daily[index], _reading(row, at, at))
            current = _latest(current, _reading(row, at, stamp))
        if running and (not current or running["at"] > current["at"]):
            current = running
        report[feed] = dict(current=current or dict(state="unobserved"), days=[
            dict(start=first + i*DAY, **(value or dict(state="unobserved")))
            for i, value in enumerate(daily)])
    return report
