"""Single owner portal. Never relay browser credentials or accept arbitrary upstreams."""
import gzip
import hashlib
import hmac
import http.client
import json
import logging
import os
import secrets
import threading
import time
from collections import deque
from contextlib import closing
from http import HTTPStatus
from http.cookies import SimpleCookie, CookieError
from urllib.parse import parse_qs

HOST = "skynet-runtime-production.up.railway.app"
SITE = "skynet-owner-map.magnificentpetal128.chatgpt.site"
ROOT = "https://" + HOST
FILES = {"/"+p for p in (
    "style.css control.css desk.css favicon.svg feed.js data.js strategy.js horizons.js ui.js "
    "guide.js office.js progress.js requests.js funds.js control.js inbox.js questions.json "
    "answers.json agenda.json").split()}
COOKIE = "__Host-skynet"
LOG = logging.getLogger("skynet")
TTL = 12 * 3600
LOCK = threading.Lock()
_sessions = {}
_attempts = deque()
_setup = None


def configured():
    return all(len(os.getenv(k,"")) >= 40 for k in ("SKYNET_MAP_TOKEN","SKYNET_BRIDGE"))


def upstream(path, data=None):
    headers = {"OAI-Sites-Authorization":"Bearer "+os.environ["SKYNET_MAP_TOKEN"],
               "X-Skynet-Bridge":os.environ["SKYNET_BRIDGE"], "User-Agent":"Skynet-Owner/1.0",
               "Cache-Control":"no-cache", "Accept-Encoding":"identity"}
    if data is not None:
        headers.update({"Content-Type":"application/json","X-Skynet-Form":"owner-v1"})
    with closing(http.client.HTTPSConnection(SITE,timeout=12)) as conn:
        conn.request("GET" if data is None else "POST",path,data,headers)
        r = conn.getresponse()
        body = r.read(4_000_001)
        if len(body)>4_000_000 or r.status not in (200,201,400,401,403,409,413,503):
            raise ValueError("Invalid response")
        return r.status, r.getheader("Content-Type","").split(";")[0], body


def setup_code():
    global _setup
    if not configured():
        return "Внешний вход не настроен."
    code = secrets.token_urlsafe(16)
    with LOCK:
        _setup = (time.monotonic()+600,hashlib.sha256(code.encode()).digest())
    return (f"Настроить вход в Skynet\n{ROOT}/setup\nЛогин kirtan\n"
            f"Одноразовый код на 10 минут\n{code}\nВведи его только на этой странице. "
            "Новый пароль задай на сайте. После смены пароля все старые сеансы завершатся.")


def _derive(password,salt):
    return hashlib.scrypt(password.encode(),salt=salt,n=2**15,r=8,p=3,maxmem=64*1024**2).hex()


def authenticate(store,user,password,code=None):
    global _setup
    with LOCK:
        now = time.monotonic()
        while _attempts and _attempts[0]<now-300:
            _attempts.popleft()
        if code is not None:
            if not _setup or now>=_setup[0] or not hmac.compare_digest(
                    _setup[1],hashlib.sha256(code.strip().encode()).digest()):
                return None
            if user!="kirtan" or not 15<=len(password.strip())<=256:
                return None
            salt=secrets.token_bytes(16)
            encoded=salt.hex()+":"+_derive(password,salt)
            with store._db_lock,store.db:
                store.db.execute("INSERT OR REPLACE INTO settings VALUES('web-password:v1',?)",(encoded,))
            _sessions.clear()
            _setup=None
        else:
            if len(_attempts)>=10:
                return None
            _attempts.append(now)
            with store._db_lock:
                row=store.db.execute("SELECT value FROM settings WHERE key='web-password:v1'").fetchone()
            if not row or len(password)>256:
                return None
            salt,expected=row[0].split(":")
            if not hmac.compare_digest(_derive(password,bytes.fromhex(salt)),expected) or user!="kirtan":
                return None
        _attempts.clear()
        for key,deadline in list(_sessions.items()):
            if deadline<=now:
                del _sessions[key]
        token=secrets.token_urlsafe(32)
        _sessions[token]=now+TTL
        return token


def login_page(setup=False,error=False):
    title="Новый пароль" if setup else "Вход в Skynet"
    otp='<label>Код из личного бота<input name="code" required autocomplete="one-time-code"></label>' if setup else ""
    help_link=('<a href="/">Вернуться ко входу</a>' if setup else
               '<a href="/setup">Первый вход или смена пароля</a>')
    msg="Проверь данные или повтори позже." if error else ""
    return f"""<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>*{{box-sizing:border-box}}body{{background:#060e1b;color:#eaf4ff;font:16px system-ui;margin:0;display:grid;place-items:center;min-height:100vh}}
main{{width:min(390px,92vw);padding:30px;background:#0c1b2c;border:1px solid #203750;border-radius:22px}}
h1{{font-size:24px}}b,a{{color:#66dcff}}b{{letter-spacing:4px}}a{{display:block;margin:18px 0}}p{{color:#a6bdd1;line-height:1.5}}
input,button{{width:100%;font:inherit;border-radius:10px;border:1px solid #36536c;padding:12px;margin:6px 0 16px;background:#071120;color:white}}
button{{background:#6fe1ff;color:#051726;font-weight:700;cursor:pointer}}strong{{color:#ffae9c}}</style>
<main><b>SKYNET</b><h1>{title}</h1><strong>{msg}</strong><form method="post" action="{'/setup' if setup else '/login'}">
<label>Логин<input name="login" required autocomplete="username" autocapitalize="off" value="kirtan"></label>
{otp}<label>Пароль{' · от 15 символов' if setup else ''}<input name="password" type="password" required maxlength="256"
 autocomplete="{'new-password' if setup else 'current-password'}" minlength="15"></label>
<button>{'Сохранить и войти' if setup else 'Войти'}</button></form>{help_link}
<p>Для первого входа или сброса пароля отправь /web своему боту Skynet в Telegram. Код действует 10 минут. Введи его в поле кода на странице «Новый пароль». Для обычного входа используй свой пароль.</p></main></html>""".encode()


def application(store,settings=None):
    def handle(environ,start_response):
        def reply(code,body=b"",mime="text/html",extra=()):
            headers=[("Content-Type",mime+"; charset=utf-8"),("Cache-Control","private, no-store"),
                     ("X-Content-Type-Options","nosniff"),("Referrer-Policy","same-origin"),
                     ("Strict-Transport-Security","max-age=31536000"),
                     ("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")]
            start_response(f"{code} {HTTPStatus(code).phrase}",headers+list(extra))
            return [body]
        method=environ["REQUEST_METHOD"]
        path=environ["PATH_INFO"]
        query=environ.get("QUERY_STRING","")
        if environ.get("HTTP_HOST")!=HOST or method not in ("GET","POST"):
            return reply(403)
        if method=="POST" and environ.get("HTTP_ORIGIN")!=ROOT and not (
                path in ("/owner-dialogue","/owner-processes") and "HTTP_ORIGIN" not in environ):
            # Privacy settings can suppress Origin on a native form submission.
            # Require browser-provided proof of exact same origin in that case.
            if (path not in ("/login","/setup","/logout")
                    or environ.get("HTTP_ORIGIN") not in (None,"null")
                    or environ.get("HTTP_SEC_FETCH_SITE")!="same-origin"):
                return reply(403)
        raw=None
        if method=="POST":
            n=int(environ.get("CONTENT_LENGTH") or "0")
            if not 0<=n<=256000:
                return reply(413)
            raw=environ["wsgi.input"].read(n)
        def valid_session(session):
            with LOCK:
                return _sessions.get(session, 0) > time.monotonic()

        def dialogue(session=None):
            from .web_dialogue import respond, signed
            try:
                payload=json.loads(raw)
            except (ValueError, RecursionError):
                return reply(400)
            from . import processes
            if isinstance(payload,dict) and payload.get("probe") is True:
                result=respond(store,settings,payload)
            else:
                with processes.track("web") as action:
                    result=respond(store,settings,payload)
                    if "error" in result:
                        action["status"]="failed"
            # Logout or bridge rotation during inference invalidates the reply.
            if session is not None:
                if not valid_session(session):
                    return reply(401)
            elif not signed(raw, environ.get("HTTP_X_OWNER_SIGNATURE", "")):
                return reply(403)
            if "answer" in result:
                LOG.info("Owner dialogue reply channel=%s source=%s",
                         "portal" if session is not None else "map",
                         "partial" if result.get("partial") else result.get("source","model"))
            elif "error" in result:
                LOG.warning("Owner dialogue rejected channel=%s code=%s",
                            "portal" if session is not None else "map",result["error"])
            return reply(200,json.dumps(result,ensure_ascii=False).encode(),"application/json")
        if path=="/owner-processes" and method=="POST":
            from . import processes
            if query or not processes.signed(raw,environ.get("HTTP_X_OWNER_SIGNATURE","")):
                return reply(403)
            return reply(200,json.dumps(processes.snapshot(store,settings)).encode(),"application/json")
        if path=="/owner-dialogue" and method=="POST":
            from .web_dialogue import signed
            if (query or len(raw)>64000 or environ.get("CONTENT_TYPE")!="application/json" or
                    not signed(raw,environ.get("HTTP_X_OWNER_SIGNATURE",""))):
                return reply(403)
            return dialogue()
        cookies=SimpleCookie()
        try:
            cookies.load(environ.get("HTTP_COOKIE",""))
        except CookieError:
            return reply(400)
        sid=cookies[COOKIE].value if COOKIE in cookies else ""
        ok=valid_session(sid)
        if method=="POST" and path in ("/login","/setup","/logout"):
            token=""
            if path=="/logout":
                with LOCK:
                    _sessions.pop(sid,None)
            else:
                if len(raw)>5000 or environ.get("CONTENT_TYPE")!="application/x-www-form-urlencoded":
                    return reply(400)
                form=parse_qs(raw.decode(),max_num_fields=4)
                token=authenticate(store,form.get("login",[""])[0],form.get("password",[""])[0],
                                   form.get("code",[""])[0] if path=="/setup" else None)
                if not token:
                    return reply(401,login_page(path=="/setup",True))
            header=f"{COOKIE}={token}; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age={TTL if token else 0}"
            return reply(303,extra=[("Location","/"),("Set-Cookie",header)]+
                         ([] if token else [("Clear-Site-Data",'"cache", "storage"')]))
        if method=="GET" and (path=="/setup" or path=="/" and not ok):
            return reply(200,login_page(path=="/setup"))
        if not ok:
            return reply(401)
        if path=="/api/owner" and method=="GET" and query=="processes=1":
            from . import processes
            data=processes.snapshot(store,settings)
            if not valid_session(sid):
                return reply(401)
            return reply(200,json.dumps(data).encode(),"application/json")
        if path=="/api/owner":
            if query not in ("","mail","finance=1"):
                return reply(404)
            if method=="POST":
                if (environ.get("HTTP_X_SKYNET_FORM")!="owner-v1" or
                    environ.get("CONTENT_TYPE")!="application/json" or query):
                    return reply(403)
                obj=json.loads(raw)
                if not isinstance(obj,dict) or obj.get("kind")=="deliverMail":
                    return reply(403)
                if obj.get("kind")=="ask":
                    return dialogue(sid)
                raw=json.dumps(obj,ensure_ascii=False).encode()
        elif method!="GET" or (path!="/" and path not in FILES) or query:
            return reply(404)
        # A dropped static GET is safe to repeat once. Never replay a form,
        # an API request or a model call. Only fixed resource paths qualify.
        asset=method=="GET" and path in FILES
        try:
            status,mime,body=upstream(path+("?"+query if query else ""),raw)
        except (TimeoutError,ConnectionError,http.client.IncompleteRead):
            if not asset or not valid_session(sid):
                raise
            status,mime,body=upstream(path)
        if not valid_session(sid):
            return reply(401)
        if path=="/api/owner":
            if mime!="application/json":
                return reply(502)
        elif status!=200:
            return reply(502)
        elif path=="/":
            if b"inbox.js" not in body:
                return reply(502)
            body=body.replace(b"</header>",'<form method="post" action="/logout"><button>Выйти</button></form></header>'.encode(),1)
        elif mime=="text/html":
            return reply(502)
        if (asset and status==200 and path.endswith((".js",".css")) and len(body)>1024
                and "gzip" in (x.strip().lower() for x in environ.get("HTTP_ACCEPT_ENCODING","").split(","))):
            return reply(status,gzip.compress(body,compresslevel=5),mime,
                         [("Content-Encoding","gzip"),("Vary","Accept-Encoding")])
        return reply(status,body,mime)
    def app(environ,start_response):
        try:
            return handle(environ,start_response)
        except Exception as exc:
            LOG.warning("Owner portal request failed type=%s",type(exc).__name__)
            start_response("502 Bad Gateway",[("Cache-Control","no-store"),("Content-Type","text/plain; charset=utf-8")])
            return ["Карта временно недоступна. Повтори позже.".encode()]
    return app


def serve(store,settings=None):
    from waitress import serve as run
    run(application(store,settings),host="0.0.0.0",port=8080,threads=8,connection_limit=64,
        max_request_body_size=256000,max_request_header_size=16384,channel_timeout=90)
