import base64
import os
import unittest
from unittest.mock import patch

from pilots.browser_desk import PAGE, _session, driver
from pilots.screen_match import Frame, locate


def raster(*lines):
    colors = {".": b"\xff\xff\xff\xff", "#": b"\0\0\0\xff"}
    return Frame(len(lines[0]), len(lines), b"".join(colors[c] for c in "".join(lines)))


ICON = raster("###", "#.#", "###")


class ScreenMatch(unittest.TestCase):
    def test_move_to_bottom_right_without_old_coordinates(self):
        old = raster("###..", "#.#..", "###..", ".....")
        new = raster(".....", "..###", "..#.#", "..###")
        ref = old.crop(0, 0, 3, 3)
        self.assertNotEqual(new.crop(0, 0, 3, 3), ref)
        self.assertEqual(locate(new, ref), (2, 1, 3, 3))

    def test_duplicate_overlap_and_occlusion(self):
        self.assertIsNone(locate(raster("#####", "#.#.#", "#####"), ICON))
        self.assertIsNone(locate(raster("##.", "#.#", "###"), ICON))
        self.assertIsNone(locate(ICON, raster("...", "...", "...")))

    def test_never_wrap_over_row_boundary_or_shift_channels(self):
        wrapped = raster("..##", "#.#.", "####", "#...")
        self.assertIsNone(locate(wrapped, ICON))
        shifted = Frame(3, 4, b"x" + ICON.pixels + b"y"*11)
        self.assertIsNone(locate(shifted, ICON))

    def test_invalid_frame_and_crop(self):
        with self.assertRaises(ValueError):
            Frame(True, 1, b"1234")
        with self.assertRaises(ValueError):
            Frame(3, 3, b"tiny")
        with self.assertRaises(ValueError):
            ICON.crop(-1, 0, 3, 3)
        self.assertNotIn("pixels", repr(ICON))

    @unittest.skipUnless(driver() or os.getenv("RUNNER_OS") == "Linux", "ChromeDriver unavailable")
    def test_local_crm_screenshot(self):
        # Reuse the isolated driver without adding a URL or command to its dispatch.
        with patch("pilots.form_workspace.run", self._inspect):
            _session("audit-form", batch_data="crm")

    def _inspect(self, call, element, folder, case):
        page = folder / "crm.html"
        page.write_text(PAGE, encoding="utf-8")
        call("POST", "/url", {"url": page.as_uri()})

        def script(code):
            return call("POST", "/execute/sync", {"script": code, "args": []})

        def capture():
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
        self.assertNotEqual(found, tuple(original))
        self.assertEqual(found, tuple(script(bounds)))
        script("""
            const copy = target.cloneNode(true);
            copy.id = 'other';
            copy.style.top = '210px';
            document.body.appendChild(copy);
        """)
        self.assertIsNone(locate(capture(), reference))
        # Same geometry, nearly identical label. A single match must be the
        # intended control, even when the lookalike precedes it on screen.
        script("""
            const other = document.getElementById('other');
            other.textContent = target.textContent + '!';
            other.style.top = '90px';
        """)
        self.assertEqual(locate(capture(), reference), tuple(script(bounds)))
        script("""
            document.getElementById('other').remove();
            target.textContent = 'Changed';
        """)
        self.assertIsNone(locate(capture(), reference))
        self.assertTrue(script("return document.querySelector('section').hidden"))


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
