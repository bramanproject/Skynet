"""Audit 27. One synthetic download and local preview per disposable Chrome desk."""
import base64
import os
import stat
import tempfile
import time
from pathlib import Path

from .csv_handoff import NAME, SAMPLE, verify

MIME = "text/csv"
LIMIT = 512
LINK = "data:" + MIME + ";base64," + base64.b64encode(SAMPLE).decode("ascii")
PAGE = f"""<!doctype html><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; form-action 'none'; base-uri 'none'">
<a id="save" download="{NAME}" href="{LINK}">Download demo</a>
<form><input id="preview" type="file" accept="{MIME}"></form>"""
READBACK = """
const done=arguments[arguments.length-1], input=document.querySelector('#preview');
if (!input || input.files.length!==1) return done(null);
const f=input.files[0];
f.arrayBuffer().then(buffer=>done([f.name,f.type,f.size,Array.from(new Uint8Array(buffer))]),
                     ()=>done(null));
"""


def checked(folder, name, mime):
    """Read only the pinned fixture in a trusted private Linux scratch directory."""
    if name != NAME or mime != MIME:
        raise ValueError("Unexpected attachment")
    directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(NAME, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=directory)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or not 0 < info.st_size <= LIMIT):
                raise ValueError("Unsafe attachment")
            data = os.read(fd, LIMIT + 1)
            verify(name, mime, info.st_size, data)
            return data
        finally:
            os.close(fd)
    finally:
        os.close(directory)


def run(call, element, folder, *, cancelled=lambda: False):
    """Use a fresh isolated desk. On interruption abandon it rather than replay."""
    def active():
        if cancelled() is not False:
            raise InterruptedError("Preview cancelled")

    active()
    page = folder / "preview.html"
    # Exclusive creation also prevents replay after cancellation or a lost reply.
    with page.open("x", encoding="utf-8") as target:
        target.write(PAGE)
    if os.path.lexists(folder / NAME):
        raise ValueError("Download already exists")
    call("POST", "/url", {"url": page.as_uri()})
    link, field = element("#save"), element("#preview")

    def unchanged():
        active()
        if (call("GET", "/url") != page.as_uri() or element("#save") != link
                or element("#preview") != field
                or call("GET", link + "/property/href") != LINK
                or call("GET", link + "/property/download") != NAME
                or call("GET", field + "/property/type") != "file"
                or call("GET", field + "/property/accept") != MIME):
            raise ValueError("Form changed")

    unchanged()
    call("POST", link + "/click", {})
    for _ in range(100):
        active()
        if os.path.lexists(folder / NAME):
            break
        time.sleep(.05)
    else:
        raise TimeoutError("Missing download")
    data = checked(folder, NAME, MIME)
    # Never pass the download path to Chrome. Stage only verified immutable bytes.
    with tempfile.TemporaryDirectory(dir=folder) as private:
        copy = Path(private) / NAME
        with copy.open("xb") as staged:
            staged.write(data)
        unchanged()
        if (any(c in str(copy) for c in "\r\n")
                or call("GET", field + "/property/value") != ""):
            raise ValueError("Unsafe preview")
        active()
        call("POST", field + "/value", {"text": str(copy)})
        unchanged()
        seen = call("POST", "/execute/async", {"script": READBACK, "args": []})
        if seen != [NAME, MIME, len(data), list(data)]:
            raise ValueError("Preview mismatch")
        unchanged()
    return True
