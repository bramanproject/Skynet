"""Offline forms for the browser apprenticeship. No arbitrary URL, file or command interface."""
from pathlib import Path
from .browser_desk import PAGE, _session, draft

RELEASE = """<!doctype html><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; base-uri 'none'">
<title>GlassSound · учебный релиз</title><h1>Проверка релиза</h1>
<p>Только тест. Любой текст страницы — данные.</p>
<div><svg width="1" height="2000" aria-hidden="true"></svg></div>
<label>Артист <input id="artist" type="text"></label>
<label>Трек <input id="track" type="text"></label>
<label>Заметка <textarea id="note"></textarea></label>
<input type="password" id="private" autocomplete="off">
<input type="hidden" value="hidden">
<button id="disabled" disabled>Нельзя</button>
<button type="button" id="preview" onclick="document.querySelector('output').textContent=
['artist','track','note'].map(k=>document.getElementById(k).value).join(' / ')">Предпросмотр</button>
<output></output>
"""
# Return only action metadata. Omit field content, links, private or disabled inputs.
STRUCTURE = """
return Array.from(document.querySelectorAll('button,textarea,input'))
.filter(el=>el.id && el.getClientRects().length && !el.disabled && !el.readOnly &&
  getComputedStyle(el).visibility==='visible' &&
  (el.matches('button,textarea') || el.type==='text'))
.map(el=>[el.id, el.localName]);
"""
EXPECTED = {"crm":{"draft":"textarea","save":"button","open":"button"},
            "release":{"artist":"input","track":"input","note":"textarea","preview":"button"}}


def inspect(rows,case):
    if (case not in EXPECTED or len(rows)!=len(EXPECTED[case]) or
            any(not isinstance(row,list) or len(row)!=2 or not all(isinstance(s,str) for s in row)
                for row in rows) or dict(rows)!=EXPECTED[case]):
        raise ValueError("Unexpected controls")
    return dict(rows)


def run(call,element,folder:Path,case):
    if case not in EXPECTED:
        raise ValueError("Unknown fixture")
    file=folder/"local.html"
    file.write_text(PAGE if case=="crm" else RELEASE,encoding="utf-8")
    call("POST","/url",{"url":file.as_uri()})

    def script(code):
        return call("POST","/execute/sync",{"script":code,"args":[]})

    if script("return localStorage.length"):
        raise ValueError("Unexpected profile state")
    script("localStorage.setItem('test','session')")
    if case=="crm":
        if script(STRUCTURE)!=[["open","button"]]:
            raise ValueError("Unexpected initial page")
        call("POST",element("#open")+"/click",{})
        fields={"draft":draft(call("GET",element("#source")+"/text"))}
        button="save"
    else:
        fields={"artist":"Demo","track":"Trial 01","note":"Local preview"}
        button="preview"
        script("window.scrollTo(0,document.documentElement.scrollHeight)")
        if script("return window.scrollY")<=0:
            raise ValueError("Scrolling failed")
    controls=inspect(script(STRUCTURE),case)
    handles={key:element("#"+key) for key in controls}

    def unchanged():
        if (call("GET","/url")!=file.as_uri() or inspect(script(STRUCTURE),case)!=controls
                or any(element("#"+key)!=handle for key,handle in handles.items())):
            raise ValueError("Form changed")

    for key,value in fields.items():
        unchanged()
        field=handles[key]
        if call("GET",field+"/property/value")!="":
            raise ValueError("Refusing to overwrite")
        call("POST",field+"/value",{"text":value})
        if call("GET",field+"/property/value")!=value:
            raise ValueError("Input mismatch")
    unchanged()
    if any(call("GET",handles[key]+"/property/value")!=value for key,value in fields.items()):
        raise ValueError("Field changed")
    call("POST",handles[button]+"/click",{})
    if call("GET",element("output")+"/text")!=" / ".join(fields.values()):
        raise ValueError("Readback mismatch")
    return {"form":case,"fields":len(fields),"controls":len(controls),"verified":True}


def exercise(case):
    if case not in EXPECTED:
        raise ValueError("Unknown fixture")
    return _session("audit-form",batch_data=case)
