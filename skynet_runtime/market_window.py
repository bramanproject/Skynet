"""Rolling, source-aware observations. No text, owner preferences or URLs."""
import hashlib
from collections import Counter

DAY = 86400
CONTRACTS = frozenset(("contract","him","wwr"))


def observation(feed, stamp, seen, selected, reasons=None):
    """Match identity follows the parser's stable listing ID, shared across Dev Remotely feeds."""
    def identity(number):
        token = "dev:"+number[1:] if feed in ("dev","contract") else feed+":"+number
        return hashlib.sha256(token.encode()).hexdigest()[:32]
    ids = {identity(n):n for n in seen}
    row = [stamp, sorted(ids), sorted(identity(n) for n in selected)]
    if reasons is not None:
        row.append([reasons.get(ids[k]) if ids[k] not in selected else None for k in row[1]])
    return row


def append(history, sample):
    stamp = sample[0]
    # One successful reservation per feed every >=30 minutes. Replace a replay, never sum it.
    kept = [row for row in history if stamp-DAY < row[0] < stamp]
    return (kept + [sample])[-48:]


def summarize(histories, stamp):
    links, projects, contracts = set(), set(), set()
    per_feed = {}
    for feed,history in histories.items():
        local_seen, local_matches = set(),set()
        runs = 0
        for at, seen, matched, *_ in history:
            if not stamp-DAY < at <= stamp:
                continue
            runs += 1
            local_seen.update(seen)
            local_matches.update(matched)
        if runs:
            per_feed[feed] = (runs,len(local_seen),len(local_matches))
            links.update(local_seen)
            target = contracts if feed in CONTRACTS else projects
            target.update(local_matches)
    return dict(links=len(links),projects=len(projects-contracts),contracts=len(contracts),feeds=per_feed)


def headline(result):
    if not result["feeds"]:
        return "За 24 ч пока нет успешных проверок с суточным учётом."
    return (f"За 24 ч · уникальных карточек с корректной ссылкой — {result['links']}. "
            f"Прошли отбор хотя бы раз · проектов — {result['projects']}, "
            f"контрактных вакансий — {result['contracts']}.")

def rejections(histories, stamp):
    """Latest observation wins across feeds. Any match in the window takes precedence."""
    latest, passed = {}, set()
    for feed, history in sorted(histories.items()):
        for at, seen, matched, *extra in history:
            if not stamp-DAY < at <= stamp:
                continue
            passed.update(matched)
            reasons = extra[0] if extra and len(extra[0]) == len(seen) else [None]*len(seen)
            for key, code in zip(seen,reasons):
                if key not in latest or at > latest[key][0]:
                    latest[key] = (at,code)
    return Counter(code for k,(_,code) in latest.items() if k not in passed)
