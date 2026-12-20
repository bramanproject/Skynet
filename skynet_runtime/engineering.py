"""Local regression probes selected by live feed health. Never execute generated source."""
from datetime import datetime, timezone
from email.utils import format_datetime
import ast
import json
import logging

from . import market, wwr
from .director_core import installed_revision

LOG = logging.getLogger("skynet")
REASONS = {"empty":"нет записей", "stale":"нет свежих карточек",
           "filtered":"свежие карточки не прошли отбор", "format":"ошибка формата"}
CASES = ("fresh","expired","unsafe","unrelated","duplicate")
CLOCK = datetime(2026,1,15,12,tzinfo=timezone.utc)


def diagnose(state,stamp):
    if state.get("blocked") or not 0<=stamp-state.get("attempt",0)<10800:
        return None
    if state.get("status")=="format":
        return "format"
    if state.get("status")!="ok" or state.get("dry_runs",0)<3:
        return None
    stats = state.get("stats",{})
    if stats.get("match")!=0:
        return None
    if not stats.get("read"):
        return "empty"
    return "filtered" if stats.get("fresh") else "stale"


def probe(feed,case):
    """Replay one synthetic input through the production reader without fetching any URL."""
    if feed not in market.FEEDS or case not in CASES:
        raise ValueError
    from datetime import timedelta
    when = CLOCK-timedelta(hours=48 if case=="expired" else 1)
    copies = 2 if case=="duplicate" else 1
    title = "Design" if case=="unrelated" else "Integration"
    detail = "Experience with webhooks" if case=="unrelated" else "Implement webhook delivery"
    if case=="unsafe":
        detail += " captcha"
    if feed in ("dev","contract","him"):
        if feed=="him":
            entry = dict(guid="https://himalayas.app/companies/example/jobs/sample",title=title,
                         employmentType="Contractor",pubDate=int(when.timestamp()),
                         expiryDate=int(CLOCK.timestamp())+3600,description=detail)
        else:
            entry = dict(url="https://devremotely.com/jobs/example",title=title,
                         date_published=when.isoformat(),content_text=detail,
                         _job=dict(type="freelance" if feed=="dev" else "contract",
                                   remote=True,location="worldwide"))
        payload = json.dumps({"jobs" if feed=="him" else "items":[entry]*copies})
        stats,seen,picks = market.parse_jobs(payload,CLOCK,feed)
    else:
        link = {"wwr":"https://weworkremotely.com/remote-jobs/example",
                "wl":"https://www.weblancer.net/jobs/test-123/sample-123/",
                "fl":"https://www.fl.ru/projects/123/sample.html"}[feed]
        if feed!="wwr" and case!="unrelated":
            title = "API integration"
        item = (f"<item><link>{link}</link><title>{title}</title><pubDate>{format_datetime(when)}</pubDate>"
                f"<description>{detail}</description><region>worldwide</region><type>contract</type></item>")
        raw = ("<rss><channel>"+item*copies+"</channel></rss>").encode()
        stats,seen,picks = wwr.parse(raw,CLOCK) if feed=="wwr" else market.parse(raw,CLOCK,feed)
    if stats["read"]!=copies or len(seen)!=1 or stats["dated"]!=1:
        raise AssertionError("reader")
    if bool(picks)!=(case=="fresh") or (picks and "API" not in next(iter(picks.values()))["topics"]):
        raise AssertionError("filter")


def source(feed, cases):
    if feed not in market.FEEDS or not cases or any(c not in CASES for c in cases):
        raise ValueError
    code = ("import unittest\nfrom skynet_runtime.engineering import probe\n\n"
            f"class FeedRegression_{feed}(unittest.TestCase):\n")
    for case in cases:
        code += f"    def test_{feed}_{case}(self):\n        probe({feed!r}, {case!r})\n"
    ast.parse(code)
    return code


def advance(store,settings,previous,now):
    stamp = int(now.timestamp())
    epoch = [now.astimezone(timezone.utc).date().isoformat(),installed_revision()]
    old = previous.get("checks",{}) if previous.get("epoch")==epoch else {}
    checks = {}
    for feed in market.enabled(settings):
        reason = diagnose(store.market_state(feed),stamp)
        if not reason:
            continue
        if old.get(feed,{}).get("reason")==reason:
            checks[feed] = old[feed]
            continue
        failed = []
        for case in CASES:
            try:
                probe(feed,case)
            except Exception:
                failed.append(case)
        code = source(feed,failed or CASES)
        checks[feed] = dict(reason=reason,failed=failed,code=code)
        LOG.info("Engineering feed=%s reason=%s passed=%d total=%d", feed,reason,len(CASES)-len(failed),len(CASES))
    return dict(epoch=epoch,checks=checks)


def summary(data):
    lines = []
    for feed,item in data.get("checks",{}).items():
        n = len(item["failed"])
        lines.append(f"{market.FEEDS[feed][0]} · {REASONS[item['reason']]} · учебные проверки {len(CASES)-n}/{len(CASES)}.")
    if lines:
        lines.append("Сначала исправить сбой чтения или отбора." if any(v["failed"] for v in data["checks"].values())
                     else "Контрольные примеры прошли. Проверить охват источников. Спрос пока не подтверждён.")
    return "\n".join(lines)


def panel(store,settings,owner,code=False):
    from . import workshop, release
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError
    state = workshop.state(store,owner)
    result = state.get("engineering",{})
    if code:
        return "\n".join(v["code"] for v in result.get("checks",{}).values()) or "Нет активных тестов источников."
    return (release.runtime(store)+"\n"+workshop.status(store,owner)+
            "\n/engineering tests · исходник проверок. Самостоятельная запись кода в GitHub выключена.")
