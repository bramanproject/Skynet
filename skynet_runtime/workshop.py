"""Owner-started, durable local builds. Only the packaged Linevia template is eligible."""
from datetime import datetime, timezone
import hashlib
import json
import logging
import re

from . import market, sales
from .director_core import installed_revision

LOG = logging.getLogger("skynet")
START = {"строй скайнет","строй skynet","начни строить скайнет","продолжай строить скайнет",
         "запусти сборку","запусти разработку скайнета","запусти мастерскую","/build"}
STOP = {"останови сборку","останови мастерскую","останови разработку скайнета","/build off"}
REPORT = {"что ты построил","как идет разработка","как идет сборка","статус сборки","/build status"}
DOWNLOAD = {"пришли продукт","пришли linevia","пришли сборку","/product"}


def _key(owner):
    if type(owner) is not int or owner<=0:
        raise PermissionError
    return f"workshop:v1:{owner}"


def state(store,owner):
    with store._db_lock:
        row = store.db.execute("SELECT value FROM settings WHERE key=?",(_key(owner),)).fetchone()
        return json.loads(row[0]) if row else {}


def _save(store,owner,data):
    store.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                     (_key(owner),json.dumps(data,ensure_ascii=False)))


def control(store,settings,owner,message_id,enabled):
    if owner not in settings.telegram_allowed_user_ids:
        raise PermissionError
    with store._db_lock,store.db:
        store.db.execute("BEGIN IMMEDIATE")
        data = state(store,owner)
        if message_id<=data.get("message",0):
            return status(store,owner)
        data.update(enabled=enabled,message=message_id)
        _save(store,owner,data)
    if enabled and not store.is_paused():
        tick(store,settings,owner)
    return status(store,owner)


def _render():
    from pilots.crm_product import render
    page = render()
    if (not page.startswith("<!doctype html>") or "connect-src 'none'" not in page
            or "__SAMPLE__" in page or len(page.encode())>256000):
        raise ValueError("Invalid product template")
    return page


class _FeedSnapshot:
    """Share each read between diagnostics and project counts for one attempt."""
    def __init__(self, store):
        self.store = store
        self.feeds = {}

    def market_state(self, feed):
        if feed not in self.feeds:
            self.feeds[feed] = self.store.market_state(feed)
        return self.feeds[feed]

    def fingerprint(self):
        raw=json.dumps(self.feeds,sort_keys=True,separators=(",",":"))
        return [sorted(self.feeds),hashlib.sha256(raw.encode()).hexdigest()]

    def current(self):
        # Called under BEGIN IMMEDIATE so a second writer cannot race the save.
        return all(self.store.market_state(k) == v for k, v in self.feeds.items())


def _coverage(snapshot, settings, baseline, now):
    from . import engineering, ideas
    try:
        diagnostics = engineering.advance(snapshot, settings, baseline, now)
    except Exception as exc:
        LOG.warning("Engineering review failed type=%s", type(exc).__name__)
        diagnostics = {"unavailable": True}
    try:
        report = ideas.evaluate(snapshot, settings, now)
    except (ValueError, KeyError, TypeError, OSError):
        report = None
    return diagnostics, report


def tick(store,settings,owner):
    before = state(store,owner)
    if (not before.get("enabled") or store.is_paused()
            or owner not in settings.telegram_allowed_user_ids):
        return
    now = datetime.now(timezone.utc)
    try:
        revision = installed_revision()
        cached = before.get("page","")
        # Immutable Railway build. Re-render on new release, corruption or prior failure.
        reuse = (revision and revision==before.get("revision") and cached and not before.get("error")
                 and hashlib.sha256(cached.encode()).hexdigest()==before.get("digest"))
        page = cached if reuse else _render()
        digest = hashlib.sha256(page.encode()).hexdigest()
        changed = page!=before.get("page") or digest!=before.get("digest")
        result = dict(page=page,digest=digest,revision=installed_revision(),
                      builds=before.get("builds",0)+int(changed),error=False)
    except (OSError,ValueError,RuntimeError):
        result = dict(error=True)
    from . import skill_cycle
    previous = before.get("skill",{})
    try:
        result["skill"] = skill_cycle.advance(previous,now)
    except Exception as exc:
        # A failed validation cannot leave the enhanced reader enabled.
        result["skill"] = {}
        LOG.warning("Skill validation failed type=%s",type(exc).__name__)
    from . import text_lab
    result.update(text_lab.review(store,settings,before,now))
    from .department_briefs import collect
    try:
        result["briefs"] = collect(revision) if revision else []
    except Exception as exc:
        result["briefs"] = []
        LOG.warning("Brief preparation unavailable type=%s",type(exc).__name__)
    result["media_check"] = None
    if any(b["id"] == "media-20261221" for b in result["briefs"]):
        from .media_sync import self_check
        try:
            result["media_check"] = self_check()
        except Exception as exc:
            LOG.warning("Media check unavailable type=%s",type(exc).__name__)
        if before.get("revision") != revision or before.get("media_check") != result["media_check"]:
            LOG.info("Media synthetic check passed=%s",result["media_check"])
    # A broken feed must not prevent creating the product.
    try:
        stats = market.daily_stats(store,settings,now)
        live = sales.candidates(store,settings,owner,now)
        result.update(links=stats["links"],projects=sum(not n.startswith(("c","r","h")) for n,_ in live))
    except (ValueError,KeyError,TypeError,OSError):
        result.update(links=None,projects=None)
    # Retry only coverage, outside the write lock. Never promote a mixed
    # snapshot or use the discarded attempt as a second daily observation.
    baseline = before.get("engineering", {})
    if baseline.get("pending"):
        baseline = baseline["previous"]
    for attempt in range(2):
        snapshot = _FeedSnapshot(store)
        result["engineering"], result["ideas"] = _coverage(
            snapshot, settings, baseline, datetime.now(timezone.utc))
        with store._db_lock,store.db:
            store.db.execute("BEGIN IMMEDIATE")
            if store.is_paused() or state(store,owner)!=before:
                return
            result["feed_stamp"]=snapshot.fingerprint()
            if not snapshot.current():
                if not attempt:
                    continue
                # Preserve the last verified baseline for the next tick without
                # publishing it as fresh. Independent skill rollbacks must commit.
                result["engineering"] = dict(unavailable=True, pending=True, previous=baseline)
                result["ideas"] = None
            if (result.get("error") or before.get("digest")!=result.get("digest")
                    or before.get("revision")!=result.get("revision")):
                LOG.info("Build cycle valid=%s",not result.get("error"))
            if result["ideas"] and result["ideas"]!=before.get("ideas"):
                report = result["ideas"]
                LOG.info("Idea scan feeds=%d examined=%d candidates=%d",report["covered"],
                         report["examined"],len(report["candidates"]))
            changed_skill = result["skill"] != previous
            changed_briefs = result["briefs"] != before.get("briefs",[])
            before.update(result,checked=now.strftime("%Y-%m-%d %H:%M UTC"))
            _save(store,owner,before)
        break
    if changed_briefs:
        LOG.info("DepartmentBrief v1 sha=%s areas=%s", revision,
                 ",".join(b["area"] for b in result["briefs"]) or "none")
    if changed_skill and result["skill"]:
        skill = result["skill"]
        LOG.info("Skill cycle action=%s base=%d passed=%d total=%d",
                 skill["action"],skill["baseline"],skill["passed"],skill["tested"])


def status(store,owner):
    data = state(store,owner)
    if not data.get("enabled"):
        return "Мастерская выключена. Для запуска напиши «Строй Скайнет»."
    if store.is_paused():
        return "Мастерская на общей паузе. Возобновить — /resume."
    lines = ["Мастерская включена. Проверка после фоновых задач, при перезапуске и каждые 5 минут в ожидании."]
    if data.get("checked"):
        lines.append("Последняя проверка "+data["checked"]+".")
    from . import engineering
    diagnostic = data.get("engineering",{})
    if diagnostic.get("unavailable"):
        lines.append("Не удалось проверить качество источников.")
    elif diagnostic.get("checks"):
        lines.append(engineering.summary(diagnostic))
    if data.get("error"):
        lines.append("Ошибка сборки. Повтор в следующем цикле.")
    elif data.get("digest"):
        lines.append(f"Linevia · HTML собран локально. Версия {data['digest'][:10]}. Сборок {data['builds']}. "
                     "Для получения напиши «Пришли продукт».")
    if data.get("links") is not None:
        lines.append(f"Уникальных ссылок за сутки {data['links']}. Разовых проектов в текущей подборке {data['projects']}.")
    if data.get("revision") == installed_revision() and data.get("media_check") is True:
        lines.append("Медиастудия · пройдены четыре проверки синтетических таймкодов. Видео не проверялось.")
    from .skill_cycle import summary
    lines.append(summary(data.get("skill",{})))
    lines.append("Публикации и изменения GitHub не выполняются. Остановка — «Останови мастерскую».")
    return "\n".join(lines)


def product(store,owner):
    data = state(store,owner)
    if not data.get("page") or data.get("error"):
        return None
    payload = data["page"].encode()
    if hashlib.sha256(payload).hexdigest()!=data.get("digest") or payload!=_render().encode():
        return None
    return payload

def intent(phrase):
    # Explicit imperatives only. No fuzzy matching of quoted, negated or multi-action messages.
    clean = re.sub(r"^(?:скайнет[, ]+|skynet[, ]+)?(?:пожалуйста[, ]+)?","",phrase)
    clean = re.sub(r"(?:,? пожалуйста| прямо сейчас| сейчас)$","",clean)
    if clean in START or clean in {"запусти мастерскую linevia","собери linevia","начинай сборку linevia",
                                  "собери продукт","запусти сборку linevia","начни строить skynet"}:
        return True
    if clean in STOP or clean in {"останови сборку linevia","выключи мастерскую"}:
        return False
    return None


def desktop(store,settings,owner):
    """Owner snapshot only. Product delivery is independent."""
    from collections import Counter
    from .release import runtime
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError
    now = datetime.now(timezone.utc)
    stats = market.daily_stats(store,settings,now)
    _, cards, _ = market.overview(store,settings,owner,now)
    topics = Counter(t for _,card in cards for t in set(card["topics"]))
    top = "\n".join(f"{name} · {count}" for name,count in topics.most_common(3))
    calls, cost = store.usage_today()
    return desktop_page(now.strftime("%d.%m.%Y %H:%M UTC"),stats["links"],stats["projects"],
                        store.status()["jobs"].get("queued",0),status(store,owner),runtime(store),
                        market.funnel(store,settings,owner,now),top,stats["contracts"],
                        f"С начала суток UTC · вызовов {calls} · оценка по журналу ${cost:.6f}")


def desktop_page(stamp,links,projects,queued,build,server,details="",top="",contracts=0,usage=""):
    from html import escape
    stamp,build,server,details,top,usage = map(escape,(stamp,build,server,details,top,usage))
    return ("""<!doctype html><html lang="ru"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Skynet · Рабочее место</title><style>
    *{box-sizing:border-box}body{margin:0;background:#101721;color:#eff4ff;font:16px/1.55 system-ui}
    main{max-width:950px;margin:auto;padding:clamp(16px,4vw,44px);overflow-wrap:anywhere}
    header,nav{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:24px}
    header{justify-content:space-between}strong{letter-spacing:.18em}small,h2{color:#adbed5;font-size:14px}
    button{background:transparent;border:1px solid #384960;color:inherit;padding:10px 15px;border-radius:22px;cursor:pointer}
    [aria-pressed=true]{background:#b7f3df;color:#102429}article,.kpi span{background:#1a2636;border-radius:18px;padding:18px}
    article{white-space:pre-line;margin:14px 0}h2{margin:0 0 10px}
    .kpi{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
    .kpi span{font-size:14px}.kpi b{display:block;font-size:34px;color:#a4eed8}
    @media(max-width:650px){.kpi{grid-template-columns:repeat(2,1fr)}}
    </style></head>"""+f"""<body><main><header><strong>SKYNET / DESK</strong><small>Снимок · {stamp}</small></header>
    <nav><button id="overviewTab" aria-pressed="true">Сводка</button>
    <button id="marketTab" aria-pressed="false">Отбор</button><button id="serverTab" aria-pressed="false">Сервер</button></nav>
    <div id="overviewPane"><h2>За 24 часа и текущая очередь</h2><div class="kpi">
    <span><b>{int(links)}</b>Уникальных ссылок</span><span><b>{int(projects)}</b>Проектов</span>
    <span><b>{int(contracts)}</b>Контрактных вакансий</span><span><b>{int(queued)}</b>В очереди сейчас</span></div>
    <article><h2>Темы в текущей подборке · до трёх</h2>{top or 'Подходящих карточек пока нет.'}</article>
    <article><h2>Расходы API</h2>{usage}</article></div>
    <div id="marketPane" hidden><article><h2>Проверки и причины отсева</h2>{details}</article></div>
    <div id="serverPane" hidden><article>{server}</article><article>{build}</article>
    <small>Сборка на сервере не подтверждает публикацию сайта. Продукт отдельно · «Пришли продукт».</small></div>
    <p><small>Чтобы обновить снимок, напиши в Telegram «Пришли рабочий стол».</small></p></main>"""+"""
    <script>
    const tabs=["overview","market","server"];
    for(const id of tabs) document.getElementById(id+"Tab").onclick=()=>{
      for(const key of tabs){
        document.getElementById(key+"Tab").setAttribute("aria-pressed",String(id===key));
        document.getElementById(key+"Pane").hidden=id!==key;
      }
    };
    </script></body></html>""").encode()
