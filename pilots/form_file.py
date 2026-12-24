"""Audit 27. One synthetic download and local preview per disposable Chrome desk."""
import base64
import os
import stat
import tempfile
import time
from pathlib import Path

from .csv_handoff import NAME, SAMPLE, verify
from .csv_workbook import workbook

MIME = "text/csv"
LIMIT = 512
XLSX_NAME = "demo-checks.xlsx"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
XLSX_SAMPLE = workbook(SAMPLE.decode("ascii"), ("record", "checks"))


def _fixture(name):
    if type(name) is str and name == NAME:
        return MIME, SAMPLE, LIMIT
    if type(name) is str and name == XLSX_NAME:
        return XLSX_MIME, XLSX_SAMPLE, len(XLSX_SAMPLE)
    raise ValueError("Unexpected attachment")


def _form(name):
    mime, sample, _ = _fixture(name)
    link = "data:" + mime + ";base64," + base64.b64encode(sample).decode("ascii")
    page = f"""<!doctype html><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; form-action 'none'; base-uri 'none'">
<a id="save" download="{name}" href="{link}">Download demo</a>
<form><input id="preview" type="file" accept="{mime}"></form>"""
    return mime, link, page


_, LINK, PAGE = _form(NAME)
READBACK = """
const done=arguments[arguments.length-1], input=document.querySelector('#preview');
if (!input || input.files.length!==1) return done(null);
const f=input.files[0];
if (f.size!==arguments[0]) return done(null);
f.arrayBuffer().then(buffer=>done([f.name,f.type,f.size,Array.from(new Uint8Array(buffer))]),
                     ()=>done(null));
"""


def checked(folder, name, mime):
    """Read only the pinned fixture in a trusted private Linux scratch directory."""
    expected_mime, sample, limit = _fixture(name)
    if type(mime) is not str or mime != expected_mime:
        raise ValueError("Unexpected attachment")
    directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=directory)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or not 0 < info.st_size <= limit):
                raise ValueError("Unsafe attachment")
            data = os.read(fd, limit + 1)
            if name == NAME:
                verify(name, mime, info.st_size, data)
            elif info.st_size != len(sample) or data != sample:
                raise ValueError("Unexpected workbook")
            return data
        finally:
            os.close(fd)
    finally:
        os.close(directory)


def run(call, element, folder, *, name=NAME, cancelled=lambda: False):
    """Use a fresh isolated desk. On interruption abandon it rather than replay."""
    def active():
        if cancelled() is not False:
            raise InterruptedError("Preview cancelled")

    active()
    mime, href, html = _form(name)
    page = folder / "preview.html"
    # Exclusive creation also prevents replay after cancellation or a lost reply.
    with page.open("x", encoding="utf-8") as target:
        target.write(html)
    if os.path.lexists(folder / name):
        raise ValueError("Download already exists")
    call("POST", "/url", {"url": page.as_uri()})
    link, field = element("#save"), element("#preview")

    def unchanged():
        active()
        if (call("GET", "/url") != page.as_uri() or element("#save") != link
                or element("#preview") != field
                or call("GET", link + "/property/href") != href
                or call("GET", link + "/property/download") != name
                or call("GET", field + "/property/type") != "file"
                or call("GET", field + "/property/accept") != mime):
            raise ValueError("Form changed")

    unchanged()
    call("POST", link + "/click", {})
    for _ in range(100):
        active()
        if os.path.lexists(folder / name):
            break
        time.sleep(.05)
    else:
        raise TimeoutError("Missing download")
    data = checked(folder, name, mime)
    # Never pass the download path to Chrome. Stage only verified immutable bytes.
    with tempfile.TemporaryDirectory(dir=folder) as private:
        copy = Path(private) / name
        with copy.open("xb") as staged:
            staged.write(data)
        unchanged()
        if (any(c in str(copy) for c in "\r\n")
                or call("GET", field + "/property/value") != ""):
            raise ValueError("Unsafe preview")
        active()
        call("POST", field + "/value", {"text": str(copy)})
        unchanged()
        seen = call("POST", "/execute/async", {"script": READBACK, "args": [len(data)]})
        if seen != [name, mime, len(data), list(data)]:
            raise ValueError("Preview mismatch")
        unchanged()
    return True
