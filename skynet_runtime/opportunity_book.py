"""Private CRM projection of all enabled market snapshots. No new access or outreach."""
from hashlib import sha256
from . import market, sales, wwr

PATTERNS = {"dev":market.DEV, "contract":market.DEV, "him":market.HIMALAYAS,
            "fl":market.CARD, "wl":market.WL, "wwr":wwr.LINK}


def identity(source,url):
    if not isinstance(url,str) or len(url)>512:
        return None
    match = PATTERNS[source].fullmatch(url)
    if not match or market.SECRET.search(url) or market.CONTACT.search(url):
        return None
    token = source+":"+match[1] if source in ("fl","wl") else url.rstrip("/")
    return sha256(token.encode()).hexdigest()


def project(feeds,owner,now):
    stamp = market._stamp(now)
    groups, health = {}, {}
    invalid = 0
    for source in sorted(feeds):
        if source not in PATTERNS:
            continue
        snap = feeds[source]
        ttl = 7200 if source in ("him","wwr") else 3600
        success = snap.get("success")
        live = (market.eligible(snap,now) and type(success) is int and 0<=stamp-success<ttl)
        health[source] = "blocked" if snap.get("blocked") else "fresh" if live else "stale"
        latest = set(snap.get("latest",[]))
        votes = snap.get("votes",{}).get(str(owner),{})
        for number, row in snap.get("cards",{}).items():
            key = identity(source,row.get("url"))
            at = row.get("at")
            ends = row.get("expires",at+market.LIFETIME if type(at) is int else None)
            topics = row.get("topics")
            if (not key or type(at) is not int or type(ends) is not int or
                    not isinstance(topics,list) or not topics or not isinstance(topics[0],str)
                    or topics[0] not in sales.PITCH):
                invalid += 1
                continue
            group = groups.setdefault(key,dict(key=key,sources={},topics=set(),rejected=False))
            status = health[source]
            if live and (number not in latest or not 0<=stamp-at<market.LIFETIME or stamp>=ends):
                status = "inactive"
            # One live observation takes precedence over an old alias within a feed.
            if group["sources"].get(source)!="fresh":
                group["sources"][source]=status
            if status=="fresh":
                group["topics"].add(topics[0])
            vote = votes.get(number)
            if vote and vote[1] < 0:
                group["rejected"]=True
    records=[]
    for key in sorted(groups):
        row=groups[key]
        topics=row.pop("topics")
        row["topic"]=next(iter(topics)) if len(topics)==1 else None
        row["state"]=("rejected" if row.pop("rejected") else "inactive" if not topics
                      else "conflict" if len(topics)>1 else "candidate")
        records.append(row)
    return dict(records=records,health=health,invalid=invalid)


def panel(store,settings,owner,now,page=1):
    """Owner-only navigation through a live projection. Only local references leave the store."""
    import re
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError("Owner required")
    if type(page) is not int or not 1<=page<=999:
        return "Выбери страницу командой /sales crm 1."
    with store._db_lock:
        feeds={source:store.market_state(source) for source in market.enabled(settings)}
    book=project(feeds,owner,now)
    labels={"fresh":"свежая","stale":"нет свежих данных","blocked":"блокировка","inactive":"архив"}
    active=[r for r in book["records"] if r["state"]=="candidate"]
    lines=[f'CRM · карточек {len(book["records"])} · кандидатов {len(active)}',
           "Это результаты отбора. Переговоры и оплата не подтверждены."]
    if not feeds:
        return "В CRM нет подключённых лент."
    for source,status in book["health"].items():
        lines.append(market.FEEDS[source][0]+" · "+labels[status])
    lines.append("Скрыто владельцем %d, требуют сверки %d, некорректных записей %d." % (
        sum(r["state"]=="rejected" for r in book["records"]),
        sum(r["state"]=="conflict" for r in book["records"]),book["invalid"]))
    window=active[(page-1)*8:page*8]
    if active and not window:
        lines.append("Список изменился. Открыть заново — /sales crm")
    refs={}
    for source,snap in feeds.items():
        for number in snap.get("latest",[]):
            row=snap.get("cards",{}).get(number)
            if row and re.fullmatch(r"(?:w?[1-9][0-9]{0,11}|[dchr][0-9]{1,15})",number):
                key=identity(source,row.get("url"))
                refs[key,source]=number
    for row in window:
        links=[]
        for source,state in row["sources"].items():
            ref=refs.get((row["key"],source))
            suffix="/work "+ref if ref and state=="fresh" else labels[state]
            links.append(market.FEEDS[source][0]+" · "+suffix)
        lines.append(row["topic"]+" — "+", ".join(links))
    if window:
        lines.append("/sales calc — проверить время и затраты по номеру из /work")
    if page*8<len(active):
        lines.append(f"Дальше — /sales crm {page+1}")
    return "\n".join(lines)
