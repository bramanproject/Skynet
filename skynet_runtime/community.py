"""Public RSS headlines only. Never fetch article URLs, comments or attachments."""
import json
import logging
import re
from datetime import datetime, timezone, timedelta
from xml.etree import ElementTree as ET

HN = "https://news.ycombinator.com/rss"
HABR = "https://habr.com/ru/rss/hubs/artificial_intelligence/articles/"
FEEDS = {HN: ("Hacker News", "news.ycombinator.com"), HABR: ("Хабр", "habr.com")}
TOPICS = (
    ("Модели", re.compile(r"\b(llms?|gpt|deepseek|ollama|qwen|gemma|claude|inference|vllm|openrouter|llama)\b|инференс|языков\w* модел",re.I)),
    ("Автоматизация", re.compile(r"\b(agents?|agentic|mcp|automation|workflow|n8n|rag|crm)\b|агент|автоматизац",re.I)),
    ("ИИ", re.compile(r"\b(ai|ml|ии|нейросет\w*|embeddings?|transformers?)\b",re.I)),
)
log = logging.getLogger("skynet")


def canonical(feed, number):
    if not re.fullmatch(r"[1-9][0-9]{0,11}", number):
        raise ValueError("Invalid article number")
    if feed == HN:
        return "https://news.ycombinator.com/item?id=" + number
    if feed == HABR:
        return f"https://habr.com/ru/articles/{number}/"
    raise ValueError("Unknown feed")


def parse(feed, text):
    if feed not in FEEDS or len(text)>200000 or re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.I):
        raise ValueError("Unexpected RSS input")
    root = ET.fromstring(text)
    if root.tag != "rss":
        raise ValueError("Not an RSS feed")
    entries = {}
    for item in root.findall("channel/item")[:80]:
        title = " ".join((item.findtext("title") or "").split())[:140]
        if not title:
            continue
        # Reconstruct internal discussion links from numeric IDs only.
        for field in ("comments", "guid", "link"):
            raw = (item.findtext(field) or "").strip()
            if feed == HN:
                match = re.fullmatch(r"https?://news\.ycombinator\.com/item\?id=([1-9][0-9]{0,11})",raw)
            else:
                match = re.fullmatch(r"https://habr\.com/ru/(?:companies/[\w-]+/)?articles/([1-9][0-9]{0,11})/?(?:[?#].*)?",raw)
            if match:
                entries.setdefault(match[1], title)
                break
    if not entries:
        raise ValueError("No recognized RSS item identifiers")
    items = []
    for number, title in entries.items():
        for topic, rx in TOPICS:
            if rx.search(title):
                # Prevent titles from introducing a second link, mention or bot command.
                clean = re.sub(r"[^\w +,()–—-]", " ", title)
                items.append([topic, number, " ".join(clean.split())])
                break
    items.sort(key=lambda x: [label for label,_ in TOPICS].index(x[0]))
    return json.dumps({"read":len(entries),"items":items[:15]},ensure_ascii=False)


def report(store, settings):
    if not getattr(settings, "community_feeds", False):
        return "Сбор материалов отключён."
    lines = ["Инструменты и ИИ · заголовки из открытых лент", "Не проверены. Автоустановка отключена."]
    for feed, (name, _) in FEEDS.items():
        row = store.feed_snapshot(feed)
        if not row:
            lines.append(f"\n{name} · нет сохранённой ленты. Проверь /sources.")
            continue
        fetched = datetime.fromisoformat(row["fetched_at"])
        if datetime.now(timezone.utc)-fetched > timedelta(hours=36):
            lines.append(f"\n{name} · данные устарели. Проверь /sources.")
            continue
        data = json.loads(row["evidence_text"])
        lines.append(f"\n{name} · {fetched:%d.%m %H:%M} UTC · просмотрено {data['read']}")
        if not data["items"]:
            lines.append("Совпадений по темам нет.")
        for topic, number, title in data["items"][:3]:
            lines.append(f"{topic} · {title[:100]}\n{canonical(feed, number)}")
    return "\n".join(lines)
