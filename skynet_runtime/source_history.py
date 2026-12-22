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


def remember(state, stamp):
    """Keep only the last settled aggregate per UTC day in the collector transaction."""
    first = (stamp // DAY - 6) * DAY
    reading = _reading(state, stamp, stamp)
    rows = {r["at"]//DAY:r for r in state.get("project_days", [])
            if isinstance(r,dict) and type(r.get("at")) is int and first <= r["at"] <= stamp}
    day = stamp // DAY
    rows[day] = _latest(rows.get(day), reading)
    state["project_days"] = [rows[k] for k in sorted(rows)]


def _describe(row):
    from .source_audit import LABELS, LOSS_LABELS
    if not row:
        return "нет наблюдения"
    label = LABELS.get(row.get("state"), "нет наблюдения")
    if "active" not in row:
        return label
    counts = row.get("losses") or {}
    reasons = [f"{title} {counts[k]}" for k,title in LOSS_LABELS.items() if k in counts]
    if row["excluded"] and not reasons:
        reasons.append("причины неизвестны")
    return " · ".join([label, f'активны {row["active"]}, истекли {row["expired"]}, '
                       f'отсеяны {row["excluded"]}', *reasons])


def panel(store, settings):
    from datetime import datetime, timezone
    from .market import FEEDS, enabled
    stamp = int(datetime.now(timezone.utc).timestamp())
    lines = ["Ленты проектов · 7 дней UTC. Последняя завершённая проверка каждого дня. "
             "Карточки могут повторяться в разных снимках."]
    with store._db_lock:
        states = {k:store.market_state(k) for k in enabled(settings) if k in PROJECT_FEEDS}
    for feed,state in states.items():
        fresh = summarize({feed:[state]}, stamp)[feed]
        lines.append("\n"+FEEDS[feed][0]+" · сейчас · "+_describe(fresh["current"]))
        saved = {r["at"]//DAY:r for r in state.get("project_days",[])
                 if isinstance(r,dict) and type(r.get("at")) is int and r["at"] <= stamp}
        for day in fresh["days"]:
            date = datetime.fromtimestamp(day["start"],timezone.utc).strftime("%d.%m")
            row = saved.get(day["start"]//DAY)
            if "at" in day:
                row = _latest(row, {k:v for k,v in day.items() if k != "start"})
            lines.append(date+" · "+_describe(row))
    if not states:
        lines.append("Нет подключённых лент разовых проектов.")
    return "\n".join(lines)
