"""Audit 61. Offline replay for one synthetic opportunity, without side effects."""
import re


_TOPICS = ("CRM", "Таблицы", "API", "Telegram-бот")
_SOURCES = ("dev", "contract", "him", "fl", "wl", "wwr")
# No milestone on one axis advances either of the other two.
_TRANSITIONS = {
    "talks": ("bid", ("unknown",)),
    "won": ("bid", ("talks",)),
    "lost": ("bid", ("talks",)),
    "started": ("work", ("unknown",)),
    "delivered": ("work", ("started", "revision")),
    "revision": ("work", ("delivered",)),
    "accepted": ("work", ("delivered",)),
    "partial": ("payment", ("unknown",)),
    "paid": ("payment", ("unknown", "partial")),
    "refunded": ("payment", ("partial", "paid")),
}


def _timeline(key, events, cutoff):
    """Deduplicate identical retries. Sequence is per card and starts at one."""
    if type(events) not in (tuple, list) or len(events) > 500:
        raise ValueError("Invalid history")
    entries = {}
    for row in events:
        if type(row) is not dict or type(row.get("at")) is not int or row["at"] <= 0:
            raise ValueError("Invalid record")
        if row["at"] >= cutoff:
            continue
        if row.keys() != {"key", "seq", "at", "event"} or row["key"] != key:
            raise ValueError("Invalid record")
        seq, name = row["seq"], row["event"]
        if (type(seq) is not int or seq <= 0 or type(name) is not str
                or name not in _TRANSITIONS):
            raise ValueError("Invalid milestone")
        item = row["at"], name
        if entries.setdefault(seq, item) != item:
            raise ValueError("Conflicting retry")
    previous = 0
    for expected, seq in enumerate(sorted(entries), 1):
        at, name = entries[seq]
        if seq != expected or at < previous:
            raise ValueError("Incomplete or reversed history")
        previous = at
        yield at, name


def trace(card, source, events, *, as_of):
    """Use a frozen opportunity_book candidate and its chosen source at intake.

    Times are integer UTC seconds before as_of. Payment labels describe a
    rehearsal only. No amounts, receipts, authorizations or actions are inferred.
    Only a closed bid contributes an outcome for opportunity_fit.assess.
    """
    if (type(card) is not dict or card.get("state") != "candidate"
            or type(card.get("key")) is not str or not re.fullmatch("[0-9a-f]{64}", card["key"])
            or card.get("topic") not in _TOPICS or source not in _SOURCES
            or type(card.get("sources")) is not dict or card["sources"].get(source) != "fresh"
            or type(as_of) is not int or as_of <= 0):
        raise ValueError("Invalid intake snapshot or cutoff")

    result = dict(bid="unknown", work="unknown", payment="unknown", outcome=None)
    for at, name in _timeline(card["key"], events, as_of):
        axis, allowed = _TRANSITIONS[name]
        if result[axis] not in allowed or (axis != "bid" and result["bid"] != "won"):
            raise ValueError("Unexpected transition")
        result[axis] = name
        if name in ("won", "lost"):
            result["outcome"] = dict(key=card["key"], source=source, topic=card["topic"],
                                     closed=at, result=name)
    return result
