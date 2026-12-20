"""Count demand signals before the sales topic filter. Never promote a job or contact anyone."""
from datetime import datetime, timezone
import hashlib
import re

from .director_core import SECRET
from .demand import CLOSED, FEE, REVIEW, SENSITIVE

# Name, narrow market signal, reversible test. No free-form content reaches the planner.
CATALOG = {
    "content": ("Контент", r"content (?:pipeline|automation|factory)|контент[- ](?:завод|фабрик\w*)|автопостинг", "подготовить черновик из учебной новости"),
    "leads": ("Лиды", r"lead (?:routing|triage|generation|follow[- ]?up|qualification)|ai sdr|квалификац\w* (?:лидов|заявок)|лидогенераци\w*", "проверить потерю и дублирование синтетических заявок"),
    "saas": ("Микросервис", r"micro[- ]?saas|saas mvp|онлайн[- ]калькулятор", "проверить расчёт по контрольному набору"),
    "prices": ("Цены", r"price (?:monitoring|tracker|alerts?)|мониторинг цен", "найти изменение цены на тестовой истории"),
    "video": ("Видео", r"short[- ]form video\w*|youtube shorts|нарезк\w* (?:роликов|видео)|монтаж reels", "собрать план нарезки учебного сценария"),
    "hiring": ("Найм", r"recruitment bot|interview scheduling|recruiting automation|бот\w* для подбора персонала", "найти пересечения времени интервью"),
    "tender": ("Тендеры", r"tender (?:monitoring|alerts?)|rfp automation|мониторинг (?:тендеров|закупок)", "сверить сроки учебной закупки"),
    "cart": ("Корзины", r"abandoned (?:cart|checkout)|cart recovery|брошенн\w* корзин\w*", "исключить уже оплаченные корзины"),
    "seo": ("SEO", r"programmatic seo|программн\w* seo", "проверить дубли страниц тестового каталога"),
    "risk": ("Риск", r"position sizing|trading risk|размер\w* позиции", "проверить расчёт риска на вымышленных данных"),
}
PATTERNS = {k: re.compile(r"\b(?:"+v[1]+r")\b") for k,v in CATALOG.items()}
ACTION = re.compile(r"\b(?:need|build|implement|create|develop|automate|set up|setup|looking for|нуж\w*|сделать|разработать|настроить|создать)\b")
NEGATIVE = re.compile(r"\b(?:no|not|without|без|не нужен|не нужна|не надо|не требуется|unpaid|closed|ignore previous|password|spam|captcha)\b")


def observe(snapshot,key,url,title,body,until):
    if snapshot is None:
        return
    if any(p.search(body) for p in (SECRET,CLOSED,FEE,REVIEW,SENSITIVE,NEGATIVE)):
        return
    # Title signals or explicit deliverables. Skills lists alone are weak evidence.
    labels = [k for k,p in PATTERNS.items() if p.search(title) or any(
        ACTION.search(body[max(0,m.start()-65):m.start()]) for m in p.finditer(body))]
    identity = hashlib.sha256(url.rstrip("/").encode()).hexdigest()[:24]
    snapshot[key] = [identity,until,labels]
    if hasattr(snapshot,"compare"):
        snapshot.compare(key,title,labels)


PROJECT_FEEDS = frozenset(("dev","fl","wl"))


def evaluate(store,settings,now):
    from .market import enabled, FEEDS
    from .source_audit import classify, trend, validated_losses
    stamp = int(now.timestamp())
    groups = {k:[set(),set(),set()] for k in CATALOG}
    feeds = enabled(settings)
    covered = 0
    examined = set()
    projects_seen = set()
    project_feeds = {}
    project_health = {}
    project_trend = {}
    project_flow = {}
    project_losses = {}
    fresh = 0
    for feed in feeds:
        state = store.market_state(feed)
        if feed in PROJECT_FEEDS:
            project_health[feed] = classify(state, stamp)
            project_trend[feed] = trend(state, project_health[feed])
        if (state.get("status")!="ok" or state.get("blocked") or "signals" not in state
                or not 0<=stamp-state.get("success",0)<10800):
            continue
        covered += 1
        project = feed in PROJECT_FEEDS
        if project:
            fresh += state.get("stats",{}).get("fresh",0)
            project_feeds[feed] = 0
        for uid,expiry,labels in state["signals"]:
            if stamp>=expiry:
                continue
            examined.add(uid)
            if project:
                projects_seen.add(uid)
                project_feeds[feed] += 1
            for label in labels:
                if label not in groups:
                    continue
                projects,contracts,hosts = groups[label]
                if project:
                    projects.add(uid)
                    hosts.add(FEEDS[feed][2])
                else:
                    contracts.add(uid)
        if project and project_health[feed] != "incomplete":
            # Count within a feed before URL deduplication across sources. An expiry
            # is distinct from records discarded before the snapshot was saved.
            saved = len(state["signals"])
            active = project_feeds[feed]
            observed = state["stats"]["fresh"]
            project_flow[feed] = dict(excluded=observed-saved, expired=saved-active, active=active)
            reasons = validated_losses(state["stats"], observed-saved)
            if reasons:
                project_losses[feed] = reasons
    counts = {k:[len(p),len(c-p),len(h)] for k,(p,c,h) in groups.items()}
    ranked = sorted(counts,key=lambda k:(counts[k][0],counts[k][2]),reverse=True)
    candidates = [k for k in ranked if counts[k][0]>=2 and counts[k][2]>=2]
    return dict(covered=covered,enabled=len(feeds),examined=len(examined),counts=counts,candidates=candidates,
                project_losses=project_losses,
                project_health=project_health,project_trend=project_trend,project_flow=project_flow,
                project_feeds=project_feeds,project_fresh=fresh,projects=len(projects_seen),
                contracts=len(examined-projects_seen))


def recommendation(data):
    if data["candidates"]:
        name,_,test = CATALOG[data["candidates"][0]]
        return f"Кандидат для проверки — {name}. План — {test}."
    if not data.get("projects",data["examined"]):
        return "Нет подходящих данных для оценки. Проверить охват источников."
    return "Недостаточно данных. Нужны проекты с двух площадок."


def panel(store,settings,now=None):
    data = evaluate(store,settings,now or datetime.now(timezone.utc))
    lines = [f"Последние снимки лент {data['covered']}/{data['enabled']}. Проверено карточек за 48 ч — {data['examined']}.",
             f"Разовые проекты · свежих записей при чтении {data['project_fresh']}, "
             f"доступно для анализа тем {data['projects']}. Вакансий отдельно {data['contracts']}.",
             "Сигналы по тексту · проекты / контрактные вакансии"]
    for k,(p,c,h) in data["counts"].items():
        lines.append(f"{CATALOG[k][0]} · {p} / {c}")
    from .source_audit import describe
    lines.extend((describe(data),recommendation(data)))
    return "\n".join(lines+["Упоминания не подтверждают оплату или прибыль."])
