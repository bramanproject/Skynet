"""Offline Chrome driver for fixed, bundled synthetic forms and the CRM product."""
import errno
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
import tempfile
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
    return _session(False)


def inspect_product():
    return _session(True)


def inspect_invoices(note=None):
    return _session("invoices", batch_data=note)


def inspect_recovery(note=None):
    from skynet_runtime.checkpoints import InterruptedRun
    with tempfile.TemporaryDirectory() as root:
        try:
            _session("interrupt",Path(root))
        except InterruptedRun:
            if note is not None:
                note("restart")
        else:
            raise RuntimeError("Interruption did not occur")
        return _session("resume",Path(root),batch_data=note)


class BrowserProfile(tempfile.TemporaryDirectory):
    """Allow a late Chrome profile write after WebDriver quits, without hiding errors."""

    def cleanup(self):
        for attempt in range(6):
            try:
                return super().cleanup()
            except OSError as exc:
                if exc.errno != errno.ENOTEMPTY or attempt == 5:
                    raise
                time.sleep(.05 * (2 ** attempt))


def _session(product,workspace=None,*,batch_data=None):
    binary = driver()
    if not binary:
        raise RuntimeError("ChromeDriver required for browser rehearsal")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    # Chrome disallows downloads directly to the Linux home directory.
    with BrowserProfile() as home, tempfile.TemporaryDirectory() as scratch, subprocess.Popen(
            [binary, f"--port={port}"], stdout=subprocess.DEVNULL,
            env={**{k:os.environ[k] for k in ("PATH","LANG","LC_ALL","SYSTEMROOT") if k in os.environ},
                 "HOME":home,"TMPDIR":home}) as process:
        session = ""
        def call(method, path, data=None):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60 if path == '/session' else 18)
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
            if product=="audit-form":
                options["args"].append("--user-data-dir="+str(Path(home)/"profile"))
                options["prefs"]={"credentials_enable_service":False,
                                  "profile.password_manager_enabled":False,
                                  "autofill.profile_enabled":False}
            elif workspace is not None:
                options["args"].append("--user-data-dir="+str(workspace/"profile"))
            if product and product!="audit-form":
                options["prefs"] = {"download.default_directory":scratch,"download.prompt_for_download":False,
                                    "profile.default_content_setting_values.automatic_downloads":1}
            caps = {"browserName":"chrome","goog:chromeOptions":options}
            if product == "audit-profile":
                # Driver startup can outlast the grant. Do not open the profile.
                from .profile_demo import check_open
                check_open(workspace, batch_data)
            result = call("POST","/session",{"capabilities":{"alwaysMatch":caps}})
            session = "/session/" + result["sessionId"]
            if product=="audit-form":
                from .form_workspace import run
                return run(call,element,Path(scratch),batch_data)
            if product=="crm-batch":
                from .crm_queue import browser_report
                return browser_report(call,element,Path(scratch),batch_data)
            if product in ("interrupt","resume"):
                from .invoice_desk import run
                return run(call,element,Path(scratch),workspace,product=="interrupt",note=batch_data)
            if product=="invoices":
                from .invoice_desk import run
                return run(call,element,Path(scratch),note=batch_data)
            if product=="audit-profile":
                from .profile_demo import run
                return run(call, element, Path(scratch), batch_data)
            if product=="browser-exam":
                from .browser_exam import fixture
                return fixture(call, element, Path(scratch), batch_data)
            if product:
                return _test_product(call,element,Path(scratch))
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
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()


def _test_product(call,element,folder):
    from .crm_product import render
    page = folder / "audit.html"
    page.write_text(render(),encoding="utf-8")
    call("POST","/url",{"url":page.as_uri()})

    def click(selector):
        call("POST",element(selector)+"/click",{})

    def js(script):
        return call("POST","/execute/sync",{"script":"return "+script,"args":[]})

    def wait_until(predicate):
        for _ in range(80):
            if predicate():
                return
            time.sleep(.05)
        raise RuntimeError("Browser did not reach expected state")

    def snapshot():
        return js("[document.querySelector('#total').textContent,document.querySelector('#bad').textContent,"
                  "Array.from(document.querySelectorAll('#rows tr'),r=>r.cells[0].textContent)]")

    if not js("document.querySelector('#results').hidden"):
        raise RuntimeError("A sample cannot be presented as a visitor's result")
    for width in (320,390,1024,1440):
        call("POST","/goog/cdp/execute",{"cmd":"Emulation.setDeviceMetricsOverride",
             "params":{"width":width,"height":850,"deviceScaleFactor":1,"mobile":width<600}})
        if js("document.documentElement.scrollWidth")>width:
            raise RuntimeError("Landing overflow")
        if not js("Array.from(document.querySelectorAll('a[href]')).every(a=>a.hash && document.getElementById(a.hash.slice(1)))"):
            raise RuntimeError("Missing navigation destination")
        if not js("document.querySelector('#demo').getBoundingClientRect().bottom <= innerHeight"):
            raise RuntimeError("Example is below first screen")
    for dest in ("how","questions","audit","start"):
        click('header a[href="#'+dest+'"]')
        wait_until(lambda: js("location.hash")=="#"+dest)
    for index in range(1,5):
        selector = "#questions details:nth-of-type("+str(index)+")"
        click(selector+" summary")
        if not js("document.querySelector('"+selector+"').open"):
            raise RuntimeError("Help panel failed to open")
        click(selector+" summary")
    click(".actions a")
    wait_until(lambda: js("location.hash === '#audit'"))
    click("#again")
    wait_until(lambda: js("!document.querySelector('#results').hidden"))
    if "Всего строк — 8" not in js("narration()") or "Требуют внимания — 4" not in js("narration()"):
        raise RuntimeError("Voice summary disagrees with audit")
    initial = snapshot()
    if initial != ["8","4",["2","3","4","7"]]:
        raise RuntimeError("Browser disagrees with Python reference")
    click("#all")
    if len(snapshot()[2]) != 8:
        raise RuntimeError("Missing records")
    click("#only")
    if snapshot()!=initial:
        raise RuntimeError("Issue filter did not restore the flagged rows")
    click("#speak")
    wait_until(lambda: js("document.querySelector('#voiceInfo').textContent.length > 0"))
    click("#reset")
    if not js("document.querySelector('#results').hidden"):
        raise RuntimeError("Reset failed")
    click("summary")
    csv = 'Сумма;Почта;Имя\n"17,55";a@example.test;"x;y"\n5;A@example.test;z\n10;=bad;test\n;other@example.test;x'
    call("POST",element("#paste")+"/value",{"text":csv})
    click("#run")
    if snapshot()[:2] != ["4","4"]:
        raise RuntimeError("Paste check failed")
    click("#download")
    target = folder/"Linevia-audit.csv"
    wait_until(target.exists)
    report = target.read_text(encoding="utf-8-sig")
    if (len(report.splitlines()) != 5 or any(x in report for x in ("@", "=bad", "17,55", "x;y"))
            or report.count("Повтор почты") != 2):
        raise RuntimeError("Unexpected CSV export")
    sample = folder/"fixture.csv"

    def upload(text):
        sample.write_text(text,encoding="utf-8")
        call("POST",element("#file")+"/value",{"text":str(sample)})

    upload('email,amount\n"a@example.test",7\nz@example.test,333')
    wait_until(lambda: snapshot() == ["2","0",[]])
    upload('email,amount\n"a@example.test,7')
    wait_until(lambda: js("document.querySelector('#msg').textContent.length>0 && document.querySelector('#results').hidden"))
    upload("email,amount\n"+"z@example.test,3\n"*501)
    wait_until(lambda: js("document.querySelector('#msg').textContent.includes('500')"))
    click("#demo")
    second = folder/"broken.csv"
    second.write_text("malformed",encoding="utf-8")
    sample.write_text("email,amount\nexample@example.test,1",encoding="utf-8")
    third = folder/"last.csv"
    third.write_text("email,amount\ninvalid,1",encoding="utf-8")
    call("POST",element("#file")+"/value",{"text":"\n".join(map(str,(sample,second,third)))})
    wait_until(lambda: js("!document.querySelector('#batch').hidden"))
    if "Проверено 2 из 3" not in js("document.querySelector('#batchStatus').textContent"):
        raise RuntimeError("Batch isolation failed")
    click("#exportBatch")
    batch = folder/"Linevia-batch.csv"
    wait_until(batch.exists)
    output = batch.read_text(encoding="utf-8-sig")
    if ("2;;Не проверен" not in output or "3;1;Формат почты" not in output
            or any(x in output for x in ("@", "broken.csv", "invalid", "malformed"))):
        raise RuntimeError("Unexpected batch export")
    click("#reset")
    if not js("document.querySelector('#batch').hidden && !document.querySelector('#batchList').children.length"):
        raise RuntimeError("Batch was not cleared")
    click("#demo")
    for width in (390,1024):
        call("POST","/goog/cdp/execute",{"cmd":"Emulation.setDeviceMetricsOverride",
             "params":{"width":width,"height":900,"deviceScaleFactor":1,"mobile":width==390}})
        if js("document.documentElement.scrollWidth")>width:
            raise RuntimeError("Horizontal overflow")
    if js("performance.getEntriesByType('resource').some(r=>/^https?:/.test(r.name))"):
        raise RuntimeError("Unexpected network request")
    from skynet_runtime.workshop import desktop_page
    workspace = folder/"desk.html"
    workspace.write_bytes(desktop_page("UTC",17,2,1,"Проверка","Версия","регион — 3"))
    call("POST","/url",{"url":workspace.as_uri()})
    if js("Boolean(document.querySelector('#toolPane,#demo,input[type=file]'))"):
        raise RuntimeError("Owner dashboard must not embed the product")
    click("#marketTab")
    if not js("document.querySelector('#marketPane').innerText.includes('регион — 3')"):
        raise RuntimeError("Screening reasons missing")
    click("#serverTab")
    if not js("document.querySelector('#serverPane').innerText.includes('Версия')"):
        raise RuntimeError("Server snapshot missing")
    click("#overviewTab")
    if not js("document.querySelector('#overviewPane').innerText.includes('17')"):
        raise RuntimeError("Desktop metrics missing")
    for width in (390,1024):
        call("POST","/goog/cdp/execute",{"cmd":"Emulation.setDeviceMetricsOverride",
             "params":{"width":width,"height":900,"deviceScaleFactor":1,"mobile":width==390}})
        if js("document.documentElement.scrollWidth")>width:
            raise RuntimeError("Desktop overflow")
    if js("performance.getEntriesByType('resource').some(r=>/^https?:/.test(r.name))"):
        raise RuntimeError("Unexpected desktop network request")
    return initial


if __name__ == "__main__":
    print(rehearse())
