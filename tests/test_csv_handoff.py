"""Audit 27. Fixed local pages only. No submit control or external destination."""
import os
import time
import unittest
from unittest.mock import patch
from urllib.parse import quote

from pilots import browser_desk as desk
from pilots.csv_handoff import NAME, SAMPLE, verify


POLICY = """<!doctype html><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy"
 content="default-src 'none'; script-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">"""


class Handoff(unittest.TestCase):
    def test_metadata_and_bytes(self):
        self.assertEqual(verify(NAME, "text/csv", len(SAMPLE), SAMPLE), 3)
        for args in (("../" + NAME, "text/csv", len(SAMPLE), SAMPLE),
                     (NAME + ".txt", "text/csv", len(SAMPLE), SAMPLE),
                     (NAME, "text/plain", len(SAMPLE), SAMPLE),
                     (NAME, "text/csv", len(SAMPLE) + 1, SAMPLE),
                     (NAME, "text/csv", len(SAMPLE), SAMPLE.replace(b"1;", b"9;")),
                     (NAME, "text/csv", len(SAMPLE), SAMPLE[:-1]),
                     (NAME, "text/csv", len(SAMPLE), SAMPLE.decode())):
            with self.subTest(label=args[:3]), self.assertRaises(ValueError):
                verify(*args)

    @unittest.skipUnless(desk.driver() or os.getenv("RUNNER_OS") == "Linux", "ChromeDriver unavailable")
    def test_same_file_in_local_chrome(self):
        def fixture(call, element, folder):
            source, receiver = folder / "export.html", folder / "import.html"
            source.write_text(POLICY + '<a id="download" download="' + NAME +
                              '" href="data:text/csv;charset=utf-8,' +
                              quote(SAMPLE, safe="") + '">Export</a>', encoding="utf-8")
            receiver.write_text(POLICY + """<input type="file" id="sample" accept=".csv">
            <script>
            document.querySelector("input").onchange = async function () {
                const f = this.files[0];
                window.received = [f.name, f.type, f.size, Array.from(new Uint8Array(await f.arrayBuffer()))];
            };
            </script>""", encoding="utf-8")

            def wait(read):
                for _ in range(100):
                    result = read()
                    if result:
                        return result
                    time.sleep(.05)
                self.fail("Local handoff timed out")

            call("POST", "/url", {"url": source.as_uri()})
            self.assertEqual(call("GET", "/url"), source.as_uri())
            call("POST", element("#download") + "/click", {})
            path = folder / NAME
            wait(path.is_file)
            self.assertFalse(path.is_symlink())
            self.assertEqual(path.stat().st_size, len(SAMPLE))
            self.assertEqual(path.read_bytes(), SAMPLE)
            call("POST", "/url", {"url": receiver.as_uri()})
            self.assertEqual(call("GET", "/url"), receiver.as_uri())
            call("POST", element("#sample") + "/value", {"text": str(path)})
            name, mime, size, data = wait(lambda: call("POST", "/execute/sync", {
                "script": "return window.received || null", "args": []}))
            self.assertEqual(call("GET", "/url"), receiver.as_uri())
            return verify(name, mime, size, bytes(data))

        with patch.object(desk, "_test_product", fixture):
            self.assertEqual(desk.inspect_product(), 3)
