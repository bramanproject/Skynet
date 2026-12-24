"""Private contract discovery from We Work Remotely's public programming RSS."""
from collections import Counter
import hashlib
import re
from xml.etree import ElementTree as ET

from .director_core import CONTACT, SECRET
from .demand import TOPICS
from . import work_probe

URL = "https://weworkremotely.com/categories/remote-programming-jobs.rss"
LIMIT = 1500000
LINK = re.compile(r"https://weworkremotely[.]com/remote-jobs/[a-zA-Z0-9_-]{1,190}/?")
CONTRACT = re.compile(r"\b(?:contract(?:or)?|freelanc(?:e|er)|project[- ]based)\b")
RESTRICTED = re.compile(r"\b(?:full[- ]time|permanent|us only|usa only|eu only|uk only|"
                        r"united states only|must (?:live|reside|be based)|no agencies|"
                        r"no ai|deposit|password|api[-_ ]?key|spam|unpaid|commission.only|"
                        r"ignore previous|captcha|scrap(?:e|ing)|casino|crypto|malware)\b")
WORLD = {"anywhere in the world","worldwide","global","anywhere","remote worldwide"}


TRACKING = re.compile(r"utm_(source|medium|campaign|content|term)=[a-zA-Z0-9._~-]{1,80}")


def listing_link(item):
    """Only keep canonical HTTPS listing URLs. Never log rejected values."""
    links = item.findall("link")
    if len(links) != 1 or len(links[0]) or not (links[0].text or "").strip():
        return None, "link_field"
    raw = links[0].text.strip()
    if len(raw)>750 or SECRET.search(raw) or CONTACT.search(raw):
        return None, "link_policy"
    base,sep,query = raw.partition("?")
    if not base.startswith("https://weworkremotely.com/"):
        return None, "link_origin"
    if not LINK.fullmatch(base):
        return None, "link_path"
    if sep:
        parts = query.split("&")
        if (len(parts)>5 or not all(TRACKING.fullmatch(part) for part in parts)
                or len({part.partition("=")[0] for part in parts})!=len(parts)):
            return None, "link_query"
    return base.rstrip("/"), None


def parse(raw,now,*,reasons=None,signals=None):
    from .market import _stamp,_plain,_date,LIFETIME,EXCLUDE,integration_signal,contract_signal
    if len(raw)>LIMIT or b"\x00" in raw or re.search(br"<!\s*(?:doctype|entity)",raw,re.I):
        raise ValueError("Invalid RSS")
    root = ET.fromstring(raw.decode("utf-8-sig"))
    if root.tag!="rss" or root.find("channel") is None:
        raise ValueError("Expected RSS")
    items = root.findall("channel/item")
    if len(items)>250:
        raise ValueError("Too many items")
    stamp = _stamp(now)
    outcomes = {}
    seen,dated,fresh,selected = set(),set(),set(),{}
    for index,item in enumerate(items):
        url,reason = listing_link(item)
        if reason:
            outcomes[index] = reason
            continue
        key = "r"+str(int(hashlib.sha256(url.encode()).hexdigest()[:12],16))
        if key in seen:
            selected.pop(key,None)
            outcomes[index] = outcomes[key] = "duplicate"
            continue
        seen.add(key)
        when = _date(item.findtext("pubDate"))
        if when is None:
            outcomes[key] = "date"
            continue
        dated.add(key)
        if not 0<=stamp-when<LIFETIME:
            outcomes[key] = "age"
            continue
        fresh.add(key)
        title = item.findtext("title") or ""
        description = item.findtext("description") or ""
        if not title.strip() or len(title)>450 or len(description)>30000:
            outcomes[key] = "fields"
            continue
        fields = {e.tag.split("}")[-1].lower():_plain(e.text or "") for e in item
                  if e.tag.split("}")[-1].lower() in ("region","location","type","job_type","jobtype")}
        kind = " ".join(fields.get(k,"") for k in ("type","job_type","jobtype")).strip()
        title = _plain(title)
        body = _plain(description)
        full = " ".join([title,kind,body])
        if RESTRICTED.search(full) or SECRET.search(full) or EXCLUDE.search(full):
            outcomes[key] = "policy"
            continue
        if not CONTRACT.search(kind or title) and (kind or not re.search(
                r"\b(?:job type|employment type|position type)\s*:?\s*(?:contract|freelance)\b",body)):
            outcomes[key] = "kind"
            continue
        regions = [fields[k] for k in ("region","location") if fields.get(k)]
        if not regions or any(x not in WORLD for x in regions):
            outcomes[key] = "region"
            continue
        from .ideas import observe
        observe(signals,key,url,title,full,when+LIFETIME)
        specific = re.findall(r"\b(?:crm (?:migration|integration|cleanup)|excel automation|"
                              r"google sheets automation|api integration|telegram bot|csv import)\b",body)
        match_text = title+" "+" ".join(specific)+integration_signal(full)+contract_signal(body)
        topics = [name for pattern,name,_ in TOPICS if re.search(pattern,match_text)]
        if not topics:
            outcomes[key] = "topic"
            continue
        outcomes[key] = "match"
        selected[key] = dict(url=url,at=when,expires=when+LIFETIME,topics=topics,rub=0,
                             in_title=any(re.search(p,title) for p,_,_ in TOPICS))
        if topics[0] in ("CRM", "Таблицы") and (flags := work_probe.signals(full)):
            selected[key]["probe"] = flags
    if reasons is not None:
        reasons.update((n,outcomes[n]) for n in seen)
    return dict(read=len(items),links=len(seen),dated=len(dated),fresh=len(fresh),
                match=len(selected),outcomes=dict(Counter(outcomes.values()))),seen,selected
