"""One synthetic release, exactly one preview in a second tab. No submission action."""
from .release_form import advance
from .tab_navigation import verify_card

POLICY = """<!doctype html><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">"""
FORM = POLICY + """
<form onsubmit="event.preventDefault();document.body.dataset.sent='yes'">
<input id="track" required>
<input id="duet" type="checkbox" onchange="
 const guest=document.getElementById('guest');
 guest.disabled=!this.checked; guest.required=this.checked">
<input id="guest" disabled>
<button type="button" id="preview" data-count="0" onclick="
 if (!this.form.checkValidity()) return;
 const track=document.getElementById('track'), guest=document.getElementById('guest');
 const result=track.value+'/'+guest.value;
 this.dataset.count=String(Number(this.dataset.count)+1);
 document.querySelector('output').textContent=result;
 window.open('card.html?'+encodeURIComponent(result),'_blank','noopener')
">Preview</button><output></output></form>"""
CARD = POLICY + """<p id="number"></p>
<script>document.getElementById('number').textContent=decodeURIComponent(location.search.slice(1))</script>"""
READ = """
const el = id => document.getElementById(id);
return {track:el('track').value,duet:el('duet').checked,guest:el('guest').value,
 enabled:!el('guest').disabled,required:el('guest').required,previews:Number(el('preview').dataset.count),
 readback:document.querySelector('output').textContent,sent:!!document.body.dataset.sent,screen:'edit'};
"""


def fill(read, apply, duet):
    """Stop on missing progress. Never replay input, even when a step appears to be lost."""
    order = ["track"] + (["duet","guest"] if duet else []) + ["preview"]
    for expected in order:
        step = advance(read(),duet)
        if not step or step[0] != expected:
            raise ValueError("Unexpected transition")
        apply(*step)
    if advance(read(),duet) is not None:
        raise ValueError("Incomplete return")
    return True


def run(call, element, folder, duet):
    if type(duet) is not bool:
        raise ValueError("Unknown rehearsal")
    main, child = folder/"edit.html", folder/"card.html"
    main.write_text(FORM,encoding="utf-8")
    child.write_text(CARD,encoding="utf-8")
    origin = call("GET","/window")
    call("POST","/url",{"url":main.as_uri()})
    handles = {k:element("#"+k) for k in ("track","guest","duet","preview")}

    def read():
        if (call("GET","/window/handles") != [origin] or call("GET","/window") != origin
                or call("GET","/url") != main.as_uri()
                or any(element("#"+k) != v for k,v in handles.items())):
            raise ValueError("Form changed")
        return call("POST","/execute/sync",{"script":READ,"args":[]})

    def apply(key,value):
        if value is not None:
            call("POST",handles[key]+"/value",{"text":value})
            return
        call("POST",handles[key]+"/click",{})
        if key == "preview":
            expected = "Demo/" + ("Guest" if duet else "")
            target = child.as_uri()+"?"+expected.replace("/","%2F")
            verify_card(call,element,origin,main.as_uri(),target,expected)
    return fill(read,apply,duet)
