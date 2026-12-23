"""Configured-source acquisition. No model, no outreach, bounded public HTTPS."""
import hashlib
import json
import re
from datetime import timezone
from urllib.parse import urlsplit, urlunsplit
from html.parser import HTMLParser

from .safe_fetch import fetch_https
from . import community
from .safe_fetch_tool import SafeFetchTool

TEXT_LIMIT = 12000
ALLOWED_TYPES = {"text/plain","text/html","application/json","application/xml","text/xml","application/rss+xml","application/atom+xml"}


def configured_sources(settings):
    tool = SafeFetchTool(settings)
    result = {}
    for raw in getattr(settings, "evidence_sources", ())[:5]:
        try:
            if not isinstance(raw,str) or any(ch.isspace() or ord(ch)<32 or ord(ch)==127 for ch in raw):
                raise ValueError("Invalid source URL")
            host = tool.validate_request(raw)
            parts = urlsplit(raw)
            if parts.query or parts.fragment:
                raise ValueError("No query or fragment")
            url = urlunsplit(("https",host,parts.path or "/","",""))
            if len(url) <= 2048 and tool.validate_request(url) == host:
                result[url] = host
        except (ValueError, RuntimeError):
            continue
    if getattr(settings,"community_feeds",False):
        for feed, (_, host) in community.FEEDS.items():
            if len(result) < 5:
                result[feed] = host
    return list(result.items())


def schedule_evidence(store, settings, now):
    if now.tzinfo is None:
        raise ValueError("Schedule requires timezone")
    now = now.astimezone(timezone.utc)
    sources = configured_sources(settings)
    store.sync_research_sources(sources)
    if now.hour < settings.daily_hour_utc or store.is_paused():
        return []
    day = now.date().isoformat()
    ids = []
    # Rotate within each host deterministically. Restarts select the same URLs.
    groups = {}
    for url, host in sources:
        groups.setdefault(host, []).append(url)
    selected = []
    for urls in groups.values():
        start = now.date().toordinal() % len(urls) if len(urls) > 2 else 0
        selected.extend((urls[start:] + urls[:start])[:2])
    for url in selected:
        digest = hashlib.sha256(url.encode()).hexdigest()[:32]
        ids.append(store.enqueue("source_collect",{"url":url, "date":day},lane="research" if url in community.FEEDS else "revenue",priority=110,
                                 idempotency_key=f"source:{day}:{digest}"))
    return ids


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.parts = []
        self.size = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script","style","template","noscript"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script","style","template","noscript"} and self.hidden:
            self.hidden -= 1

    def handle_data(self,data):
        if not self.hidden and self.size < TEXT_LIMIT:
            value = " ".join(data.split())[:TEXT_LIMIT-self.size]
            if value:
                self.parts.append(value)
                self.size += len(value)+1


def collect_source(store, settings, url, scheduled_day=None):
    approved = dict(configured_sources(settings))
    if url not in approved:
        raise ValueError("Source is not present in trusted configuration")
    host = approved[url]
    day = store.reserve_source_fetch(url,host,scheduled_day)
    if day is None:
        return "Сбор пропущен: дневная квота или источник уже обработан."
    try:
        # Redirects for scheduled ingestion stay within the exact source host.
        feed = url in community.FEEDS
        result = fetch_https(url,{host},max_bytes=200000,timeout=15,max_redirects=0 if feed else 2,
                             public_source=True, **({"text_limit":200000} if feed else {}))
        final = result["final_url"]
        parts = urlsplit(final)
        content_type = (result.get("content_type") or "").split(";",1)[0].strip().lower()
        if (content_type not in ALLOWED_TYPES or len(final)>2048 or parts.query or parts.fragment
                or (feed and final != url)
                or (not feed and SafeFetchTool(settings).validate_request(final)!=host)):
            raise ValueError("Unsupported content or final URL")
        raw_hash = result["raw_sha256"]
        if not isinstance(raw_hash,str) or not re.fullmatch("[0-9a-f]{64}",raw_hash):
            raise ValueError("Missing source hash")
        text = result["text"][:30000]
        if feed:
            if content_type not in {"text/xml","application/xml","application/rss+xml"}:
                raise ValueError("Unexpected community feed type")
            text = community.parse(url, result["text"])
            content_type = "application/x-skynet-headlines"
        elif content_type=="text/html":
            extractor = TextExtractor()
            extractor.feed(text)
            extractor.close()
            text = " ".join(extractor.parts)
        if not feed:
            text = " ".join(text.split())[:TEXT_LIMIT]
        if not text:
            raise ValueError("No usable public text")
        evidence = {"final_url":final,"content_type":content_type,"raw_sha256":raw_hash,
                    "text_sha256":hashlib.sha256(text.encode()).hexdigest(),"text":text}
        if not store.settle_source_fetch(url,day,evidence):
            raise RuntimeError("Source reservation no longer active")
    except Exception:
        store.settle_source_fetch(url,day)
        raise
    if feed:
        data = json.loads(text)
        community.log.info("Community feed %s read=%d selected=%d",host,data["read"],len(data["items"]))
    return f"Сохранён публичный источник: {host}. Хеш: {evidence['text_sha256']}. Модель не вызывалась."
