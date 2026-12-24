"""Fixed FL.ru RSS reader and local, private sales queue. No inference or outbound actions."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
import hashlib
import json
import logging
import re
from xml.etree import ElementTree as ET

from . import ideas, wwr, market_window, work_probe, source_audit
from .demand import CARD, TOPICS
from .director_core import CONTACT, SECRET
from .model_choice import local
from .safe_fetch import ChallengeRequired, SafeFetchError, fetch_https

URL = "https://www.fl.ru/rss/all.xml"
FEEDS = {
    "wwr": ("We Work Remotely",wwr.URL,"weworkremotely.com"),
    "fl": ("FL.ru RSS", URL, "www.fl.ru"),
    "wl": ("Weblancer", "https://www.weblancer.net/rss/jobs.rss", "www.weblancer.net"),
    "him": ("Himalayas", "https://himalayas.app/jobs/api/search?country=RU&employment_type=Contractor&sort=recent&ai_training=hide",
            "himalayas.app"),
    "contract": ("Dev Remotely · контракты", "https://devremotely.com/feed/jobs.json?type=contract&limit=20", "devremotely.com"),
    "dev": ("Dev Remotely · фриланс", "https://devremotely.com/feed/jobs.json?type=freelance&limit=20", "devremotely.com"),
}
WL = re.compile(r"https://www\.weblancer\.net/(?:freelance|jobs)/[a-z0-9-]+/[a-z0-9-]+-([1-9][0-9]{0,11})/")
HIMALAYAS = re.compile(r"https://himalayas[.]app/companies/[a-zA-Z0-9_-]{1,95}/jobs/[a-zA-Z0-9_-]{1,180}/?")
DEV = re.compile(r"https://devremotely\.com/jobs/[a-zA-Z0-9_-]{1,180}/?")
INTERVAL = 1800
LIFETIME = 48 * 3600
MSK = timezone(timedelta(hours=3))
log = logging.getLogger("skynet")
BUDGET = re.compile(r"бюджет\s*:\s*([0-9][0-9 ]{0,11})\s*(?:₽|руб\.?\b|р\.)", re.I)
EXCLUDE = re.compile(r"ваканси|штатн|в штат\b|казино|накрутк|спам|массова\w* отправк|"
                     r"обойти|взлом|слив баз|фишинг|captcha|ignore previous|займ\b|крипто|"
                     r"арбитраж трафика|сбор (?:базы |личных )?контактов|покупк\w* аккаунт")
STEPS = {
    "Таблицы": "На копии сверить число строк, дубли и пустые поля. Выдать номера проблемных строк и контрольные суммы.",
    "CRM": "Составить карту полей на 10 обезличенных записях. Сверить дубли и расхождения без записи в CRM.",
    "Telegram-бот": "Собрать сценарий на вымышленных данных. Проверить обычный ввод, ошибку и повтор сообщения.",
    "API": "Согласовать поля одного запроса. Проверить тестовый ответ, тайм-аут и повтор без дубля.",
}
QUESTIONS = {name: question for _, name, question in TOPICS}


def _stamp(now):
    if now.utcoffset() is None:
        raise ValueError("Timezone required")
    return int(now.timestamp())


def _date(raw):
    if not raw or len(raw) > 80:
        return None
    try:
        try:
            value = parsedate_to_datetime(raw)
        except ValueError:
            value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return _stamp(value)
    except (ValueError, TypeError, OverflowError, IndexError, OSError):
        return None


def _plain(text):
    return " ".join(re.sub(r"<[^>]{0,500}>", " ", unescape(text)).casefold().replace("ё", "е").split())


def enabled(settings):
    feeds = ("fl",) if getattr(settings, "project_feed", False) else ()
    return feeds + tuple(key for key in ("wl","dev","contract","him","wwr") if key in getattr(settings,"extra_feeds",()))


def parse(body, now, feed="fl", *, reasons=None, signals=None):
    if len(body) > 200000 or b"\x00" in body or re.search(br"<!\s*(?:doctype|entity)", body, re.I):
        raise ValueError("Invalid XML")
    # Only allow two known encodings. Keep raw XML, descriptions and names out of storage.
    encoding = "cp1251" if re.match(br"""\s*<\?xml[^>]*encoding=['"](?:windows-1251|cp1251)['"]""",
                                    body[:200], re.I) else "utf-8-sig"
    root = ET.fromstring(body.decode(encoding))
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("Expected RSS")
    stamp = _stamp(now)
    items = root.findall("channel/item")[:120]
    seen, valid, fresh, selected = set(), set(), set(), {}
    outcomes = {} if reasons is None else reasons
    for item in items:
        url = (item.findtext("link") or "").strip()
        pattern = WL if feed == "wl" else CARD
        if len(url) > 250 or not (match := pattern.fullmatch(url)) or SECRET.search(url) or CONTACT.search(url):
            continue
        number = ("w" if feed == "wl" else "") + match[1]
        if number in seen:
            outcomes[number] = "duplicate"
            selected.pop(number, None)  # Conflicting items require manual review.
            continue
        seen.add(number)
        outcomes[number] = "date"
        when = _date(item.findtext("pubDate") or item.findtext("{http://purl.org/dc/elements/1.1/}date"))
        if when is None:
            continue
        valid.add(number)
        outcomes[number] = "age"
        if not 0 <= stamp - when < LIFETIME:
            continue
        fresh.add(number)
        outcomes[number] = "fields"
        title, detail = item.findtext("title") or "", item.findtext("description") or ""
        if not title or len(title) > 450 or len(detail) > 3500:
            continue
        text = _plain(title + " " + detail)
        outcomes[number] = "policy"
        if not EXCLUDE.search(text):
            ideas.observe(signals,number,url,_plain(title),text,when+LIFETIME)
        if EXCLUDE.search(text) or re.search(r"без (?:ии|нейросет)|отзыв[ыа]? на|бот для спама", text) or local(text)[0] != "draft":
            continue
        topics = [name for pattern, name, _ in TOPICS if re.search(pattern, text)]
        budget = BUDGET.search(_plain(title))
        rub = int(budget[1].replace(" ", "")) if budget else 0
        selected[number] = dict(url=url, at=when, topics=topics, rub=rub, probe=work_probe.signals(text),
                                in_title=any(re.search(p, _plain(title)) for p, _, _ in TOPICS))
    stats = dict(read=len(items), links=len(seen), dated=len(valid), fresh=len(fresh), match=len(selected))
    if signals is not None:
        if losses := source_audit.losses(fresh, outcomes, signals):
            stats["losses"] = losses
    return stats, seen, selected


def integration_signal(text):
    """A concrete integration deliverable, after all risk and location checks."""
    if re.search(r"\b(?:no|without|not|avoid|unrelated|experience with)\b.{0,45}\b(?:webhooks?|crm)\b",text):
        return ""
    if re.search(r"\b(?:build|implement|integrate|fix|debug|repair|configure)\b[^.!?]{0,50}\bwebhooks?\b",text):
        return " api"
    if re.search(r"\b(?:route|sync|push|send|transfer)\s+(?:new |incoming |inbound )?leads? (?:into|to) (?:our |a )?(?:crm|hubspot|salesforce)\b",text):
        return " crm"
    return ""


def contract_signal(description):
    """Explicit, locally demonstrable deliverables in contract descriptions only."""
    for sentence in re.split(r"[.!?;]",description):
        if re.search(r"\b(?:no|without|not|never|avoid|skills?|experience|familiarity|"
                     r"optional|unrelated|proficien\w*|unnecessary|exclude\w*|cannot|needn.t)\b|n['’]t\b", sentence):
            continue
        if re.search(r"\b(?:deduplicate (?:our |the )?crm (?:records|contacts|leads)|"
                     r"(?:flag|identify|clean up) duplicate e-?mails? in (?:our |the )?crm export)\b",sentence):
            return " crm"
        if re.search(r"\b(?:reconcile|verify|validate) (?:line |invoice )?(?:amounts|totals) "
                     r"in (?:our |the )?(?:excel|google sheets|csv)\b",sentence):
            return " excel"
    return ""


def parse_jobs(text, now, feed="dev", *, reasons=None, signals=None):
    him = feed=="him"
    items = json.loads(text)["jobs" if him else "items"]
    if not isinstance(items, list) or len(items)>20:
        raise ValueError("Unexpected feed")
    stamp = _stamp(now)
    seen, dated, fresh, selected = set(), set(), set(), {}
    outcomes = {}
    for idx,item in enumerate(items):
        outcomes[idx] = "invalid"
        if not isinstance(item, dict):
            continue
        url = item.get("guid" if him else "url")
        expected = HIMALAYAS if him else DEV
        if not isinstance(url,str) or not expected.fullmatch(url) or SECRET.search(url) or CONTACT.search(url):
            continue
        number = {"dev":"d", "contract":"c", "him":"h"}[feed]+str(int(hashlib.sha256(url.encode()).hexdigest()[:12],16))
        outcomes.pop(idx)
        if number in seen:
            outcomes[idx] = "duplicate"
            outcomes[number] = "duplicate"
            selected.pop(number,None)
            continue
        seen.add(number)
        outcomes[number] = "date"
        when = item.get("pubDate") if him else _date(item.get("date_published"))
        if type(when) is not int:
            continue
        dated.add(number)
        outcomes[number] = "age"
        if not 0 <= stamp-when < LIFETIME:
            continue
        fresh.add(number)
        outcomes[number] = "fields"
        title = item.get("title")
        if not isinstance(title,str) or not title:
            continue
        if him:
            expiry = item.get("expiryDate")
            regions, zones = item.get("locationRestrictions",[]), item.get("timezoneRestrictions",[])
            if type(expiry) is not int or not isinstance(regions,list) or not isinstance(zones,list):
                continue
            if item.get("employmentType")!="Contractor":
                outcomes[number] = "kind"
                continue
            if expiry<=stamp:
                outcomes[number] = "expired"
                continue
            if regions and not any(str(x).casefold() in ("russia","ru","russian federation") for x in regions):
                outcomes[number] = "region"
                continue
            if zones and not any(str(x) in ("3","3.0","+3","UTC+03:00") for x in zones):
                outcomes[number] = "zone"
                continue
            tags = item.get("categories",[])
            extra = str(item.get("description",""))+" "+str(item.get("excerpt",""))
        else:
            expiry = when + LIFETIME
            meta = item.get("_job")
            if not isinstance(meta,dict) or meta.get("type")!=("freelance" if feed=="dev" else "contract") or meta.get("remote") is not True:
                outcomes[number] = "kind"
                continue
            location = str(meta.get("location","")).strip().casefold()
            if not re.fullmatch(r"(?:remote\s*[·,/-]\s*)?(?:worldwide|anywhere|global|anywhere in the world|russia)",location):
                outcomes[number] = "region"
                continue
            tags = item.get("tags",[])
            extra = str(item.get("content_text",""))+" "+str(item.get("content_html",""))
        if not isinstance(tags,list) or not all(isinstance(t,str) for t in tags):
            continue
        body = _plain(title+" "+" ".join(tags))
        full = body+" "+_plain(extra)
        if len(full)>12000 or EXCLUDE.search(full) or SECRET.search(full) or re.search(
                r"deposit|captcha|password|api[-_ ]?key|access token|bulk|spam|unpaid|commission.only|"
                r"crypto|casino|scrap[ei]|malware|no ai|ignore previous|full.time|us only|closed|no longer accepting",full):
            outcomes[number] = "policy"
            continue
        ideas.observe(signals,number,url,_plain(title),full,min(expiry,when+LIFETIME))
        if him:
            # A casual mention of Excel or an API in required skills alone is insufficient.
            body += " " + " ".join(re.findall(
                r"\b(?:crm (?:migration|integration|cleanup)|excel automation|google sheets automation|"
                r"api integration|telegram bot|csv import)\b",full))
        if feed in ("him", "contract"):
            body += contract_signal(_plain(extra))
        body += integration_signal(full)
        topics = [name for pattern, name, _ in TOPICS if re.search(pattern,body)]
        outcomes[number] = "match" if topics else "topic"
        if topics:
            selected[number] = dict(url=url,at=when,expires=expiry,topics=topics,rub=0,probe=work_probe.signals(full),
                                    in_title=any(re.search(p,_plain(title)) for p,_,_ in TOPICS))
    if reasons is not None:
        reasons.update((n,outcomes[n]) for n in seen)
    stats = dict(read=len(items),links=len(seen),dated=len(dated),fresh=len(fresh),match=len(selected),
                 outcomes=dict(Counter(outcomes.values())))
    if signals is not None and feed in ideas.PROJECT_FEEDS:
        if losses := source_audit.losses(fresh, outcomes, signals):
            stats["losses"] = losses
    return stats, seen, selected


def _due(state, stamp):
    return not state.get("blocked") and state.get("due",0) <= stamp


def schedule(store, settings, now, feed="fl"):
    if feed not in enabled(settings) or store.is_paused():
        return None
    stamp = _stamp(now)
    if not _due(store.market_state(feed), stamp):
        return None
    slot = stamp // INTERVAL
    return store.enqueue("project_rss", {"slot": slot, "feed":feed}, lane="revenue", priority=120,
                         idempotency_key=f"{feed}-rss:v1:{slot}")


def collect(store, settings, job, now):
    stamp = _stamp(now)
    feed = job["payload"].get("feed")
    if (feed not in enabled(settings) or job.get("owner_telegram_user_id") is not None
            or job["payload"] != {"slot": stamp // INTERVAL, "feed":feed} or store.is_paused()):
        return "Проверка пропущена."

    def reserve(state):
        if _due(state, stamp) and not store.is_paused():
            state.update(attempt=stamp, due=stamp+(3600 if feed in ("him","wwr") else INTERVAL), status="running",reason="started",blocked=False)
            return True
    if not store.update_market(reserve,feed):
        return "Проверка уже зарезервирована."
    stats, seen, selected = {}, set(), {}
    status, reason = "unavailable","network"
    reasons = {}
    from . import text_lab
    signals = text_lab.snapshot(store,settings)
    name,url,host = FEEDS[feed]
    try:
        # The JSON feed requires a constant query. Never accept user or task URLs.
        json_feed = feed in ("dev","contract","him")
        opts = {"text_limit":200000} if json_feed else {"public_source":True,"include_bytes":True}
        if feed=="him":
            opts = {"include_bytes":True}
        response = fetch_https(url, {host}, max_bytes=wwr.LIMIT if feed=="wwr" else 768000 if feed=="him" else 200000,
                               timeout=12, max_redirects=0, **opts)
        mime = (response.get("content_type") or "").split(";")[0].strip().lower()
        if response["final_url"] != url:
            status,reason = "blocked","redirect"
        elif json_feed and mime in ("application/json","application/feed+json") and response["status"]==200:
            stats, seen, selected = parse_jobs(response["body"] if feed=="him" else response["text"], now,feed,reasons=reasons,signals=signals)
        elif not json_feed and (mime in ("application/rss+xml", "text/xml", "application/xml")
                or re.match(br"(?:\xef\xbb\xbf)?\s*(?:<\?xml[^>]*>\s*)?<rss[ >]",response["body"][:512])):
            if feed=="wwr":
                stats,seen,selected = wwr.parse(response["body"],now,reasons=reasons,signals=signals)
            else:
                stats, seen, selected = parse(response["body"], now,feed,reasons=reasons,signals=signals)
        elif mime=="text/html":
            status,reason = "blocked","html"
        else:
            status,reason = "format","mime"
        if stats:
            status,reason = ("format","fields") if stats["read"] and not stats["dated"] else ("ok","parsed")
    except ChallengeRequired:
        status,reason = "blocked","challenge"
    except SafeFetchError as exc:
        if str(exc) == "Public source access denied":
            status,reason = "blocked","denied"
        elif str(exc) == "Redirect limit exceeded":
            status,reason = "blocked","redirect"
        elif "size limit" in str(exc):
            status,reason = "size","bytes"
        elif str(exc).startswith("Expected a complete") or str(exc).startswith("Upstream returned"):
            reason = "http"
    except (ET.ParseError, ValueError, LookupError, TypeError, RecursionError):
        status,reason = "format","parse"
    except OSError:
        pass

    def settle(state):
        if state.get("attempt") != stamp or state.get("status") != "running":
            return None
        state.update(status=status, reason=reason, stats=stats, blocked=status == "blocked")
        if status != "ok":
            if feed in ideas.PROJECT_FEEDS:
                source_audit.record(state, stamp)
            failures = min(5, state.get("failures", 0)+1)
            state.update(failures=failures, dry_runs=0, due=stamp+min(21600, INTERVAL * 2**failures))
            return 0
        old = state.get("cards", {})
        fresh = {k:v for k,v in old.items() if k not in seen and 0 <= stamp-v["at"] < LIFETIME}
        # Only show listings present in the latest successful contractor snapshot.
        if feed in ("him","wwr") or state.get("failures"):
            fresh.clear()
        fresh.update(selected)
        cards = dict(sorted(fresh.items(), key=lambda kv: -kv[1]["at"])[:160])
        new = len(cards.keys() - old.keys())
        state["signals"] = [v for k,v in signals.items() if reasons.get(k)!="duplicate"]
        state["text_audit"] = signals.pack(reasons) if isinstance(signals,text_lab.Snapshot) else {}
        state.update(cards=cards, success=stamp, failures=0, new=new, latest=list(selected),
                     dry_runs=0 if selected else min(1000,state.get("dry_runs",0)+1))
        if feed in ideas.PROJECT_FEEDS:
            source_audit.record(state, stamp)
        return new

    sample = market_window.observation(feed,stamp,seen,selected,reasons) if status=="ok" else None
    new = store.update_market(settle,feed,observation=sample)
    if new is None:
        return "Сохранена более новая проверка."
    log.info("Project feed=%s status=%s reason=%s read=%d links=%d dated=%d fresh=%d match=%d new=%d", feed,status,reason,
             *(stats.get(k, 0) for k in ("read","links","dated","fresh","match")), new)
    if feed=="wwr" and stats:
        log.info("WWR screening %s",stats["outcomes"])
    if status != "ok":
        raise RuntimeError("Project feed " + feed + " " + status)
    return f"{name} · просмотрено {stats['read']}, новых совпадений {new}."


def shortlist(state, owner, now):
    stamp = _stamp(now)
    votes = state.get("votes", {}).get(str(owner), {})
    bias = Counter()
    for topic, value in votes.values():
        bias[topic] += value
    def score(pair):
        number, row = pair
        # Evidence and owner feedback decide priority, independent of the topic.
        preference = max(-2, min(2, bias[row["topics"][0]]))
        return (3*row["in_title"] + int(bool(row["rub"])) + preference
                + 2*int(stamp-row["at"] < 21600) + 5*int(number in votes), row["at"])
    active = [(n,r) for n,r in state.get("cards", {}).items() if 0 <= stamp-r["at"] < LIFETIME
              and stamp < r.get("expires", r["at"]+LIFETIME) and votes.get(n, [None, 0])[1] >= 0]
    return sorted(active, key=score, reverse=True)


def _time(stamp):
    return datetime.fromtimestamp(stamp, MSK).strftime("%d.%m %H:%M МСК")


def eligible(state, now):
    return state.get("status") == "ok" and not state.get("blocked")


def headline(state, owner, now, feed="fl"):
    rows = shortlist(state, owner, now) if eligible(state,now) else []
    status = state.get("status")
    if status == "ok":
        stats = state["stats"]
        lead = f"просмотрено {stats['read']}, за 48 ч {stats['fresh']}, новых совпадений {state['new']}"
    elif status == "blocked":
        lead = {"challenge":"сайт запросил проверку · /access", "denied":"серверу отказано в доступе", "html":"вместо ленты получена веб-страница",
                "redirect":"перенаправление остановлено"}.get(state.get("reason"),"доступ остановлен")
    elif status == "running" and _stamp(now) < state["due"]:
        lead = "идёт проверка"
    else:
        lead = "сбой чтения, следующая попытка позже" if status else "ожидается первая проверка"
    stamp = " · " + _time(state["attempt"]) if "attempt" in state else ""
    return f"{FEEDS[feed][0]}{stamp} · {lead}. В отборе {len(rows)}."


def overview(store, settings, owner, now):
    states = {key:store.market_state(key) for key in enabled(settings)}
    merged = {"cards":{}, "votes":{str(owner):{}}}
    lines = []
    for key,state in states.items():
        lines.append(headline(state,owner,now,key))
        if eligible(state,now):
            merged["cards"].update(state.get("cards",{}))
        merged["votes"][str(owner)].update(state.get("votes",{}).get(str(owner),{}))
    unique = {}
    for number,row in shortlist(merged,owner,now):
        unique.setdefault(row["url"],(number,row))
    return lines, list(unique.values()), all(s.get("blocked") for s in states.values())


def panel(store, settings, owner, arg="", now=None):
    if owner not in settings.telegram_allowed_user_ids:
        raise PermissionError("Owner required")
    if not enabled(settings):
        return "Автопоиск отключён."
    now = now or datetime.now(timezone.utc)
    hint = "Открыть — /work номер. В приоритет — /work номер +, скрыть — /work номер -, сброс — /work номер 0."
    parts = arg.lower().replace("−","-").split()
    if parts and not re.fullmatch(r"(?:w?[1-9][0-9]{0,11}|[dchr][0-9]{1,15})(?: [+-]| 0)?", " ".join(parts)):
        return hint
    if len(parts) == 2:
        number, action = parts
        def mark(state):
            row = state.get("cards", {}).get(number)
            if action=="0" and number in state.get("votes",{}).get(str(owner),{}):
                state["votes"][str(owner)].pop(number)
                state.get("examples",{}).get(str(owner),{}).pop(number,None)
                return True
            if not eligible(state,now) or not row or not 0 <= _stamp(now)-row["at"] < LIFETIME or _stamp(now)>=row.get("expires",row["at"]+LIFETIME):
                return None
            votes = state.setdefault("votes", {}).setdefault(str(owner), {})
            examples = state.setdefault("examples",{}).setdefault(str(owner),{})
            votes.pop(number, None)
            examples.pop(number,None)
            if action != "0":
                from .skill_lab import features
                label = 1 if action == "+" else -1
                votes[number] = [row["topics"][0],label]
                examples[number] = [_stamp(now),features(feed,row),label,
                                    hashlib.sha256(row["url"].encode()).hexdigest()]
            while len(votes) > 100:
                remove = next(iter(votes))
                votes.pop(remove)
                examples.pop(remove,None)
            return True
        feed = {"w":"wl","d":"dev","c":"contract","h":"him","r":"wwr"}.get(number[0],"fl")
        if feed not in enabled(settings) or not store.update_market(mark,feed):
            return "Номер не найден или публикация устарела."
        return "Отбор обновлён. Оценка влияет на порядок похожих задач. Отправки нет. /work"
    lines, rows, _ = overview(store,settings,owner,now)
    if parts:
        rows = [(n,r) for n,r in rows if n == parts[0]]
        if not rows:
            return "Нет в отборе. Снять отметку — /work номер 0."
    if store.is_paused():
        lines.append("Автопоиск на паузе.")
    for i, (number, row) in enumerate(rows[:3]):
        topic = row["topics"][0]
        budget = f"{row['rub']:,} ₽".replace(",", " ") if row["rub"] else "бюджет уточнить"
        when = ("Himalayas · обновлено " if number.startswith("h") else "") + _time(row["at"])
        if number.startswith("r"):
            lines.append("Источник · We Work Remotely")
        lines.append(f"№{number} · {', '.join(row['topics'])} · {budget} · {when}\n{row['url']}")
        if i == 0:
            if number.startswith(("c","h","r")):
                lines.append("Контрактная вакансия. Уточни, принимает ли заказчик работу от команды.")
            lines.append("Первый этап · " + STEPS[topic])
            if topic in ("CRM","Таблицы"):
                lines.append("Пример проверки на учебных данных — /csv demo.")
            if number.startswith(("d","c","h","r")):
                lines.append("Черновик · Hello! Could you share the scope, an anonymised input and expected "
                             "output for a small test? I would start with read-only sample data.")
            else:
                lines.append("Черновик · Здравствуйте! " + QUESTIONS[topic] +
                             " Можно увидеть обезличенный пример желаемого результата?")
    if not rows:
        lines.append("Новых подходящих задач за 48 часов в доступных лентах нет." if any(
            store.market_state(key).get("status")=="ok" for key in enabled(settings)) else
            "Свежих данных для отбора пока нет.")
    if rows:
        lines.append("Сверь полное ТЗ, статус и плату за отклик. Клиентам ничего не отправлено.")
        lines.append(hint)
    return "\n\n".join(lines)

REASONS = {
    "link_field":"нет однозначной ссылки", "link_origin":"неожиданный адрес источника",
    "link_path":"неизвестный путь вакансии", "link_query":"неизвестные параметры ссылки",
    "link_policy":"ссылка не прошла проверку",
    "invalid":"неверная ссылка или запись", "duplicate":"повтор ссылки", "date":"нет точной даты",
    "age":"вне последних 48 часов", "fields":"неполные поля", "kind":"формат занятости",
    "expired":"истёк срок", "region":"регион", "zone":"часовой пояс",
    "policy":"ограничения или риск в описании", "topic":"другая специализация"
}


def daily_stats(store,settings,now):
    return market_window.summarize(store.market_histories(enabled(settings)),_stamp(now))


def funnel(store,settings,owner,now=None):
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError("Owner required")
    stamp = _stamp(now or datetime.now(timezone.utc))
    histories = store.market_histories(enabled(settings), with_reasons=True)
    totals = market_window.summarize(histories,stamp)
    counts24 = market_window.rejections(histories,stamp)
    detail = ", ".join(f"{REASONS.get(k,'без разбивки')} — {n}" for k,n in counts24.most_common())
    lines = [market_window.headline(totals),
             "Повторы между лентами учтены один раз. Текущий отбор — /work.",
             "Последний ответ каждой ленты · МСК"]
    if detail:
        lines.insert(1,"Ни разу не прошли за 24 ч · последняя причина по каждой карточке · "+detail+".")
    for key in enabled(settings):
        state = store.market_state(key)
        name = FEEDS[key][0]
        if key in totals["feeds"]:
            runs,links,matches = totals["feeds"][key]
            lines.append(f"{name} · за 24 ч проверок {runs}, уникальных карточек {links}, прошли отбор {matches}.")
        if not eligible(state,None):
            lines.append(name+" · "+("доступ остановлен" if state.get("blocked") else "нет подтверждённой выборки"))
            if key=="wwr" and state.get("status")=="format":
                counts = state.get("stats",{}).get("outcomes",{})
                lines.extend(f"• {label} — {counts[code]}" for code,label in REASONS.items()
                             if counts.get(code) and (code.startswith("link_") or code in ("date","invalid","duplicate")))
            continue
        stats = state["stats"]
        when = _time(state["success"]) if state.get("success") else "время неизвестно"
        lines.append(f"{name} · {when} · получено {stats['read']}, совпадений {stats['match']}.")
        if state.get("dry_runs",0)>=3:
            lines.append(f"Успешных проверок подряд без совпадений — {state['dry_runs']}.")
        reasons = stats.get("outcomes")
        if not stats["read"]:
            lines.append("Площадка вернула пустой список до отбора.")
        elif reasons is not None:
            lines.extend(f"• {label} — {reasons[code]}" for code,label in REASONS.items() if reasons.get(code))
        else:
            lines.append(f"За 48 часов — {stats['fresh']}. Подробной разбивки нет.")
    if not enabled(settings):
        lines.append("Автопоиск отключён.")
    lines.append("Видна первая причина исключения. Доступ — /access. Подборка с учётом твоих оценок — /work.")
    return "\n".join(lines)
