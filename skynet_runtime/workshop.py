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


def tick(store,settings,owner):
    before = state(store,owner)
    if (not before.get("enabled") or store.is_paused()
            or owner not in settings.telegram_allowed_user_ids):
        return
    now = datetime.now(timezone.utc)
    try:
        page = _render()
        digest = hashlib.sha256(page.encode()).hexdigest()
        changed = page!=before.get("page") or digest!=before.get("digest")
        result = dict(page=page,digest=digest,revision=installed_revision(),
                      builds=before.get("builds",0)+int(changed),error=False)
    except (OSError,ValueError,RuntimeError):
        result = dict(error=True)
    # A broken feed must not prevent creating the product.
    try:
        stats = market.daily_stats(store,settings,now)
        live = sales.candidates(store,settings,owner,now)
        result.update(links=stats["links"],projects=sum(not n.startswith(("c","r","h")) for n,_ in live))
    except (ValueError,KeyError,TypeError,OSError):
        result.update(links=None,projects=None)
    with store._db_lock,store.db:
        store.db.execute("BEGIN IMMEDIATE")
        if store.is_paused() or state(store,owner)!=before:
            return
        if (result.get("error") or before.get("digest")!=result.get("digest")
                or before.get("revision")!=result.get("revision")):
            LOG.info("Build cycle valid=%s",not result.get("error"))
        before.update(result,checked=now.strftime("%Y-%m-%d %H:%M UTC"))
        _save(store,owner,before)


def status(store,owner):
    data = state(store,owner)
    if not data.get("enabled"):
        return "Мастерская выключена. Для запуска напиши «Строй Скайнет»."
    if store.is_paused():
        return "Мастерская на общей паузе. Возобновить — /resume."
    lines = ["Мастерская включена. Проверка каждые 5 минут и после перезапуска."]
    if data.get("checked"):
        lines.append("Последняя проверка "+data["checked"]+".")
    if data.get("error"):
        lines.append("Ошибка сборки. Повтор в следующем цикле.")
    elif data.get("digest"):
        lines.append(f"Linevia · HTML собран локально. Версия {data['digest'][:10]}. Сборок {data['builds']}. "
                     "Для получения напиши «Пришли продукт».")
    if data.get("links") is not None:
        lines.append(f"Уникальных ссылок за сутки {data['links']}. Разовых проектов в текущей подборке {data['projects']}.")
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
    """Self-contained owner workspace with a dated snapshot and a working local CSV tool."""
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError
    from html import escape
    from .release import runtime
    now = datetime.now(timezone.utc)
    stats = market.daily_stats(store,settings,now)
    counts = store.status()["jobs"]
    return desktop_page(now.strftime("%d.%m.%Y %H:%M UTC"),stats["links"],stats["projects"],
                        counts.get("queued",0),escape(status(store,owner)),escape(runtime(store)))


def desktop_page(stamp,links,projects,queued,build,server):
    page = _render()
    head = """<style>
    #workspace{max-width:1000px;margin:auto;padding:24px}
    #workspace nav{display:flex;gap:8px;flex-wrap:wrap}
    #workspace .brand{font:bold 13px system-ui;letter-spacing:3px}
    #workspace .stamp{font-size:12px;color:#526578;letter-spacing:0}
    #workspace button{cursor:pointer}#workspace [aria-pressed=true]{background:#123244;color:white}
    #workspace article{white-space:pre-line;line-height:1.6;margin-top:12px;overflow-wrap:anywhere}
    #workspace .kpi{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
    #workspace .kpi b{display:block;font-size:clamp(22px,5vw,40px);color:#85edce}
    #workspace .kpi span{font-size:13px;overflow-wrap:anywhere}
    @media(max-width:560px){#workspace{padding:14px}#workspace button{padding:10px;font-size:13px}}
    @media print{#workspace{display:none}}
    </style></head>"""
    body = f"""<div id="workspace">
    <header><span class="brand">SKYNET / DESK</span><span class="stamp">Снимок · {stamp}</span></header>
    <nav aria-label="Рабочее место">
      <button id="overviewTab" aria-pressed="true">Сводка</button>
      <button id="toolTab" aria-pressed="false">Аудит CSV</button>
      <button id="serverTab" aria-pressed="false">Сервер</button>
    </nav>
    <div id="overviewPane"><section><small>Поиск за сутки и текущая очередь</small>
      <div class="kpi"><span><b>{links}</b>Ссылок</span><span><b>{projects}</b>Проектов в отборе</span><span><b>{queued}</b>В очереди</span></div>
    </section><article>{build}</article>
    <p>Для проверки до 10 таблиц откройте «Аудит CSV». Данные остаются в браузере.</p></div>
    <div id="serverPane" hidden><article>{server}</article>
    <p>Это автономная копия. Для обновления попросите в Telegram «Пришли рабочий стол».</p></div>
    </div><main id="toolPane" hidden>"""
    script = """<script>
    for(const id of ["overview","tool","server"]){
      document.getElementById(id+"Tab").onclick=()=>{
        for(const key of ["overview","tool","server"]){
          document.getElementById(key+"Tab").setAttribute("aria-pressed",String(id===key));
          document.getElementById(key+"Pane").hidden=id!==key;
        }
      };
    }
    </script></body>"""
    if any(page.count(tag)!=1 for tag in ("</head>","<main>","</body>")):
        raise ValueError("Desktop template mismatch")
    return page.replace("</head>",head).replace("<main>",body).replace("</body>",script).replace(
        "<title>Linevia · Аудит таблицы</title>","<title>Skynet · Рабочее место</title>").encode()
