"""Isolated browser rehearsal. Only the bundled synthetic order form is supported."""
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
from urllib.parse import quote

from .crm_audit import audit

ELEMENT = "element-6066-11e4-a52e-4f735466cecf"
PAGE = """<!doctype html><meta charset=utf-8>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<title>Учебная CRM</title>
<h1>Проверка заявки</h1>
<button id="open" onclick="document.querySelector('section').hidden=false">Открыть заявку</button>
<section hidden>
<pre id="source">email;amount
one@example.test;7500
two@;650
same@example.test;400
four@example.test;
five@example.test;100,50
six@example.test;7500
SAME@example.test;900
eight@example.test;2150</pre>
<label>Результат <textarea id="draft"></textarea></label>
<button id="save" onclick="document.querySelector('output').textContent=document.querySelector('textarea').value">Сохранить черновик</button>
<output></output>
</section>"""


def draft(csv_text):
    rows = audit(csv_text.encode("utf-8")).splitlines()[1:]
    flagged = [line.split(";")[0] for line in rows if not line.endswith(";ok")]
    return f"Проверено строк — {len(rows)}. Сверить записи — {', '.join(flagged) or 'нет'}."


def driver():
    return shutil.which("chromedriver") or shutil.which("chromedriver", path=os.getenv("CHROMEWEBDRIVER",""))


def rehearse():
    binary = driver()
    if not binary:
        raise RuntimeError("ChromeDriver required for browser rehearsal")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with subprocess.Popen([binary, f"--port={port}"], stdout=subprocess.DEVNULL) as process:
        session = ""
        def call(method, path, data=None):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=18)
            try:
                conn.request(method, session + path, None if data is None else json.dumps(data),
                             {"Content-Type":"application/json"})
                reply = conn.getresponse()
                value = json.loads(reply.read())["value"]
                if reply.status != 200:
                    raise RuntimeError(str(value)[:350])
                return value
            finally:
                conn.close()

        def element(selector):
            return "/element/" + call("POST", "/element", {"using":"css selector","value":selector})[ELEMENT]

        try:
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError("Driver exited")
                try:
                    if call("GET","/status")["ready"]:
                        break
                except OSError:
                    pass
                time.sleep(.05)
            else:
                raise RuntimeError("Driver unavailable")
            options = {"args":["--headless=new","--disable-background-networking",
                               "--host-resolver-rules=MAP * ~NOTFOUND","--disable-sync"]}
            caps = {"browserName":"chrome","goog:chromeOptions":options}
            result = call("POST","/session",{"capabilities":{"alwaysMatch":caps}})
            session = "/session/" + result["sessionId"]
            call("POST","/url",{"url":"data:text/html;charset=utf-8,"+quote(PAGE, safe="")})
            call("POST",element("#open")+"/click",{})
            text = call("GET",element("#source")+"/text")
            summary = draft(text)
            call("POST",element("#draft")+"/value",{"text":summary})
            call("POST",element("#save")+"/click",{})
            saved = call("GET",element("output")+"/text")
            if saved != summary:
                raise RuntimeError("Draft mismatch")
            return saved
        finally:
            try:
                if session:
                    call("DELETE","")
            finally:
                process.terminate()


if __name__ == "__main__":
    print(rehearse())
