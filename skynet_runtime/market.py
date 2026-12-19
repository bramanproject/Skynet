"""Fixed FL.ru RSS reader and local, private sales queue. No inference or outbound actions."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
import logging
import re
from xml.etree import ElementTree as ET

from .demand import CARD, TOPICS
from .director_core import CONTACT, SECRET
from .model_choice import local
from .safe_fetch import SafeFetchError, fetch_https

URL = "https://www.fl.ru/rss/all.xml"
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


def parse(body, now):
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
    for item in items:
        url = (item.findtext("link") or "").strip()
        if len(url) > 250 or not (match := CARD.fullmatch(url)) or SECRET.search(url) or CONTACT.search(url):
            continue
        number = match[1]
        if number in seen:
            selected.pop(number, None)  # Conflicting items require manual review.
            continue
        seen.add(number)
        when = _date(item.findtext("pubDate") or item.findtext("{http://purl.org/dc/elements/1.1/}date"))
        if when is None:
            continue
        valid.add(number)
        if not 0 <= stamp - when < LIFETIME:
            continue
        fresh.add(number)
        title, detail = item.findtext("title") or "", item.findtext("description") or ""
        if not title or len(title) > 450 or len(detail) > 3500:
            continue
        text = _plain(title + " " + detail)
        if EXCLUDE.search(text) or local(text)[0] != "draft":
            continue
        topics = [name for pattern, name, _ in TOPICS if re.search(pattern, text)]
        budget = BUDGET.search(_plain(title))
        rub = int(budget[1].replace(" ", "")) if budget else 0
        selected[number] = dict(url=url, at=when, topics=topics, rub=rub,
                                in_title=any(re.search(p, _plain(title)) for p, _, _ in TOPICS))
    stats = dict(read=len(items), links=len(seen), dated=len(valid), fresh=len(fresh), match=len(selected))
    return stats, seen, selected


def _due(state, stamp):
    return not state.get("blocked") and state.get("due", 0) <= stamp


def schedule(store, settings, now):
    if not getattr(settings, "project_feed", False) or store.is_paused():
        return None
    stamp = _stamp(now)
    state = store.market_state()
    if not _due(state, stamp):
        return None
    slot = stamp // INTERVAL
    return store.enqueue("project_rss", {"slot": slot}, lane="revenue", priority=120,
                         idempotency_key=f"fl-rss:v1:{slot}")


def collect(store, settings, job, now):
    stamp = _stamp(now)
    if (not getattr(settings, "project_feed", False) or job.get("owner_telegram_user_id") is not None
            or job["payload"] != {"slot": stamp // INTERVAL} or store.is_paused()):
        return "Проверка пропущена."

    def reserve(state):
        if _due(state, stamp) and not store.is_paused():
            state.update(attempt=stamp, due=stamp+INTERVAL, status="running")
            return True
    if not store.update_market(reserve):
        return "Проверка уже зарезервирована."
    stats, seen, selected = {}, set(), {}
    status = "unavailable"
    try:
        response = fetch_https(URL, {"www.fl.ru"}, max_bytes=200000, timeout=12,
                               max_redirects=0, public_source=True, include_bytes=True)
        mime = (response.get("content_type") or "").split(";")[0].strip().lower()
        if response["final_url"] != URL or mime == "text/html":
            status = "blocked"
        elif mime not in ("application/rss+xml", "text/xml", "application/xml"):
            status = "format"
        else:
            stats, seen, selected = parse(response["body"], now)
            status = "format" if stats["read"] and not stats["dated"] else "ok"
    except SafeFetchError as exc:
        if str(exc) in {"Public source access denied", "Redirect limit exceeded"}:
            status = "blocked"
        elif "size limit" in str(exc):
            status = "size"
    except (ET.ParseError, ValueError, LookupError):
        status = "format"
    except OSError:
        pass

    def settle(state):
        if state.get("attempt") != stamp or state.get("status") != "running":
            return None
        state.update(status=status, stats=stats, blocked=status == "blocked")
        if status != "ok":
            failures = min(5, state.get("failures", 0)+1)
            state.update(failures=failures, due=stamp+min(21600, INTERVAL * 2**failures))
            return 0
        old = state.get("cards", {})
        fresh = {k:v for k,v in old.items() if k not in seen and 0 <= stamp-v["at"] < LIFETIME}
        fresh.update(selected)
        cards = dict(sorted(fresh.items(), key=lambda kv: -kv[1]["at"])[:160])
        new = len(cards.keys() - old.keys())
        state.update(cards=cards, success=stamp, failures=0, new=new)
        return new

    new = store.update_market(settle)
    if new is None:
        return "Сохранена более новая проверка."
    log.info("FL RSS status=%s read=%d links=%d dated=%d fresh=%d match=%d new=%d", status,
             *(stats.get(k, 0) for k in ("read","links","dated","fresh","match")), new)
    if status != "ok":
        raise RuntimeError("FL RSS " + status)
    return f"FL.ru · просмотрено {stats['read']}, новых совпадений {new}."


def shortlist(state, owner, now):
    stamp = _stamp(now)
    votes = state.get("votes", {}).get(str(owner), {})
    bias = Counter()
    for topic, value in votes.values():
        bias[topic] += value
    def score(pair):
        number, row = pair
        fit = {"Таблицы":4, "CRM":3, "Telegram-бот":2, "API":2}[row["topics"][0]]
        preference = max(-2, min(2, bias[row["topics"][0]]))
        return (fit + 3*row["in_title"] + int(bool(row["rub"])) + preference
                + 2*int(stamp-row["at"] < 21600) + 5*int(number in votes), row["at"])
    active = [(n,r) for n,r in state.get("cards", {}).items() if 0 <= stamp-r["at"] < LIFETIME
              and votes.get(n, [None, 0])[1] >= 0]
    return sorted(active, key=score, reverse=True)


def _time(stamp):
    return datetime.fromtimestamp(stamp, MSK).strftime("%d.%m %H:%M МСК")


def headline(state, owner, now):
    rows = shortlist(state, owner, now)
    status = state.get("status")
    if status == "ok":
        stats = state["stats"]
        lead = f"просмотрено {stats['read']}, за 48 ч {stats['fresh']}, новых совпадений {state['new']}"
    elif status == "blocked":
        lead = "остановлен из-за ограничения доступа или перенаправления"
    elif status == "running" and _stamp(now) < state["due"]:
        lead = "идёт проверка"
    else:
        lead = "сбой чтения, следующая попытка позже" if status else "ожидается первая проверка"
    stamp = " · " + _time(state["attempt"]) if "attempt" in state else ""
    return f"FL.ru RSS{stamp} · {lead}. В отборе {len(rows)}. /work"


def panel(store, settings, owner, arg="", now=None):
    if owner not in settings.telegram_allowed_user_ids:
        raise PermissionError("Owner required")
    if not getattr(settings, "project_feed", False):
        return "Автопоиск FL.ru отключён."
    now = now or datetime.now(timezone.utc)
    hint = "Открыть — /work номер. В приоритет — /work номер +, скрыть — /work номер -, сброс — /work номер 0."
    parts = arg.split()
    if parts and not re.fullmatch(r"[1-9][0-9]{0,11}(?: [+-]| 0)?", " ".join(parts)):
        return hint
    if len(parts) == 2:
        number, action = parts
        def mark(state):
            row = state.get("cards", {}).get(number)
            if not row or not 0 <= _stamp(now)-row["at"] < LIFETIME:
                return None
            votes = state.setdefault("votes", {}).setdefault(str(owner), {})
            votes.pop(number, None)
            if action != "0":
                votes[number] = [row["topics"][0], 1 if action == "+" else -1]
            while len(votes) > 100:
                votes.pop(next(iter(votes)))
            return True
        if not store.update_market(mark):
            return "Номер не найден или публикация устарела."
        return "Отбор обновлён. Оценка влияет на порядок похожих задач. Отправки нет. /work"
    state = store.market_state()
    rows = shortlist(state, owner, now)
    if parts:
        rows = [(n,r) for n,r in rows if n == parts[0]]
        if not rows:
            return "Нет в отборе. Снять отметку — /work номер 0."
    lines = [headline(state, owner, now)]
    if store.is_paused():
        lines.append("Автопоиск на паузе.")
    for i, (number, row) in enumerate(rows[:3]):
        topic = row["topics"][0]
        budget = f"{row['rub']:,} ₽".replace(",", " ") if row["rub"] else "бюджет уточнить"
        lines.append(f"№{number} · {', '.join(row['topics'])} · {budget} · {_time(row['at'])}\n{row['url']}")
        if i == 0:
            lines.append("Первый этап · " + STEPS[topic])
            lines.append("Черновик · Здравствуйте! " + QUESTIONS[topic] +
                         " Можно увидеть обезличенный пример желаемого результата?")
    if rows:
        lines.append("Сверь полное ТЗ, статус и плату за отклик. Клиентам ничего не отправлено.")
        lines.append(hint)
    return "\n\n".join(lines)
