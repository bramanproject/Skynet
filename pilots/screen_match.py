"""Exact visual lookup on synthetic RGBA screenshots. One fixed local CRM fixture, no clicks."""
import base64
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Frame:
    width: int
    height: int
    pixels: bytes = field(repr=False)

    def __post_init__(self):
        if (type(self.width) is not int or type(self.height) is not int
                or not 1 <= self.width <= 4096 or not 1 <= self.height <= 4096
                or self.width * self.height > 8_388_608
                or type(self.pixels) is not bytes
                or len(self.pixels) != 4 * self.width * self.height):
            raise ValueError("Invalid RGBA frame")

    def crop(self, x, y, width, height):
        if (any(type(n) is not int for n in (x, y, width, height))
                or not 0 <= x < x + width <= self.width
                or not 0 <= y < y + height <= self.height):
            raise ValueError("Invalid reference rectangle")
        stride = self.width * 4
        start = y * stride + x * 4
        return Frame(width, height, b"".join(
            self.pixels[i:i + width * 4] for i in range(start, start + height * stride, stride)))


def locate(frame, reference):
    """Return one (x, y, width, height) in screenshot pixels, otherwise None.

    Exact match at the original scale. Stop on ambiguous or excessive
    candidates. A visual match does not establish identity or permission.
    """
    w, h = reference.width, reference.height
    if not 3 <= w <= 512 or not 3 <= h <= 256:
        raise ValueError("Expected a small control")
    if w > frame.width or h > frame.height:
        return None
    rows = [reference.pixels[i:i + 4*w] for i in range(0, len(reference.pixels), 4*w)]

    # Prefer a detailed scanline over a border shared by many controls.
    changes = [sum(row[i:i+4] != row[i-4:i] for i in range(4, len(row), 4))
               for row in rows]
    if max(changes) < 2:
        return None
    anchor = changes.index(max(changes))
    stride = 4 * frame.width
    position = anchor * stride
    stop = (frame.height - h + anchor + 1) * stride
    match = None
    for _ in range(4096):
        hit = frame.pixels.find(rows[anchor], position, stop)
        if hit < 0:
            return match
        position = hit + 1
        y, offset = divmod(hit, stride)
        if offset % 4 or offset + 4*w > stride:
            continue
        top = hit - anchor * stride
        if all(frame.pixels[top + i*stride:top + i*stride + 4*w] == row
               for i, row in enumerate(rows)):
            if match is not None:
                return None
            match = (offset // 4, y - anchor, w, h)
    return None


# Decode the WebDriver PNG with the browser itself, without fetching a URL.
DECODE = """
const [encoded, done] = arguments;
const bytes = Uint8Array.from(atob(encoded), c => c.charCodeAt(0));
createImageBitmap(new Blob([bytes], {type:'image/png'})).then(bitmap => {
    const canvas = document.createElement('canvas');
    const w = canvas.width = bitmap.width, h = canvas.height = bitmap.height;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(bitmap, 0, 0);
    bitmap.close();
    const data = ctx.getImageData(0, 0, w, h).data;
    let raw = '';
    for (let i=0; i<data.length; i+=8192)
        raw += String.fromCharCode(...data.subarray(i, i+8192));
    done([w, h, btoa(raw)]);
}).catch(() => done(null));
"""


def inspect_fixture(call, element, folder):
    """Match one fixed local control in five screenshots without interacting with it."""
    from .browser_desk import PAGE

    page = folder / "crm.html"
    with page.open("x", encoding="utf-8") as target:
        target.write(PAGE)
    call("POST", "/url", {"url": page.as_uri()})

    def check_page():
        if call("GET", "/url") != page.as_uri():
            raise ValueError("Unexpected fixture URL")

    def script(code):
        check_page()
        return call("POST", "/execute/sync", {"script": code, "args": []})

    def capture():
        check_page()
        png = call("GET", "/screenshot")
        width, height, encoded = call("POST", "/execute/async", {
            "script": DECODE, "args": [png]})
        return Frame(width, height, base64.b64decode(encoded, validate=True))

    # Measure only the initial template and use the DOM as an independent
    # oracle after the pixel search. All coordinates here are integral.
    script("""
        window.target = document.getElementById('open');
        Object.assign(target.style, {position:'absolute', left:'16px', top:'90px',
            width:'180px', height:'34px', boxSizing:'border-box'});
    """)
    bounds = """
        const r = target.getBoundingClientRect();
        return [r.x, r.y, r.width, r.height].map(n => Math.round(n * devicePixelRatio));
    """
    original = script(bounds)
    reference = capture().crop(*original)
    script("target.style.left='84px'; target.style.top='146px';")
    found = locate(capture(), reference)
    if found == tuple(original) or found != tuple(script(bounds)):
        raise ValueError("Moved target not uniquely located")
    script("""
        const copy = target.cloneNode(true);
        copy.id = 'other';
        copy.style.top = '210px';
        document.body.appendChild(copy);
    """)
    if locate(capture(), reference) is not None:
        raise ValueError("Duplicate target must block selection")
    # Same geometry, nearly identical label. A single match must be the
    # intended control, even when the lookalike precedes it on screen.
    script("""
        const other = document.getElementById('other');
        other.textContent = target.textContent + '!';
        other.style.top = '90px';
    """)
    if locate(capture(), reference) != tuple(script(bounds)):
        raise ValueError("Lookalike confused with target")
    script("""
        document.getElementById('other').remove();
        target.textContent = 'Changed';
    """)
    if locate(capture(), reference) is not None:
        raise ValueError("Obsolete reference matched changed target")
    if script("return document.querySelector('section').hidden") is not True:
        raise ValueError("Unexpected fixture interaction")
    return True
