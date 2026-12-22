import os
import unittest
from unittest.mock import patch

from pilots import browser_desk as desk
from pilots.tab_navigation import visit


class Tabs(unittest.TestCase):
    def test_return_without_retyping_or_resubmitting(self):
        for fault in ("", "extra", "redirect", "changed", "wrong_card", "timeout", "late_extra"):
            with self.subTest(fault=fault):
                state = dict(handle="list", clicks=0, closed=0, writes=0)

                def call(method, path, data=None):
                    if path == "/window/handles":
                        if state["closed"] and fault == "late_extra":
                            return ["list","new"]
                        if not state["clicks"] or state["closed"] or fault == "timeout":
                            return ["list"]
                        return ["other", "card", "list"] if fault == "extra" else ["card", "list"]
                    if path == "/window":
                        if method == "GET":
                            return state["handle"]
                        if method == "DELETE":
                            self.assertEqual(state["handle"], "card")
                            state["closed"] += 1
                            return ["list"]
                        state["handle"] = data["handle"]
                    elif path == "/url":
                        if state["handle"] == "card":
                            return "about:blank" if fault == "redirect" else "file:///card.html"
                        return "file:///list.html"
                    elif path == "#query/value":
                        state["writes"] += 1
                    elif path == "#query/property/value":
                        return "" if state["closed"] and fault == "changed" else "demo"
                    elif path == "#open/property/href":
                        return "file:///card.html"
                    elif path == "#open/click":
                        state["clicks"] += 1
                    elif path == "#number/text":
                        return "999" if fault == "wrong_card" else "017"
                    else:
                        self.fail(path)

                with patch("pilots.tab_navigation.sleep"):
                    if fault:
                        with self.assertRaises(RuntimeError):
                            visit(call, str, "file:///list.html", "file:///card.html")
                    else:
                        self.assertTrue(visit(call, str, "file:///list.html", "file:///card.html"))
                self.assertEqual((state["writes"], state["clicks"]), (1, 1))
                self.assertEqual(state["closed"], int(fault in ("", "changed", "late_extra")))

    def test_external_or_unrelated_target_stops_before_input(self):
        for target in ("https://example.invalid", "file:///other/card.html"):
            with self.assertRaises(ValueError):
                visit(None, None, "file:///list.html", target)

    @unittest.skipUnless(desk.driver() or os.getenv("RUNNER_OS") == "Linux", "ChromeDriver unavailable")
    def test_local_chrome(self):
        def fixture(call, element, folder):
            listing, card = folder / "list.html", folder / "card.html"
            policy = '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; form-action \'none\'">'
            listing.write_text(policy + '<input id="query"><a id="open" href="card.html" '
                               'target="_blank" rel="noopener">017</a>', encoding="utf-8")
            card.write_text(policy + '<p id="number">017</p>', encoding="utf-8")
            call("POST", "/url", {"url": listing.as_uri()})
            return visit(call, element, listing.as_uri(), card.as_uri())

        # Supply a fixed rehearsal instead of changing the shared driver.
        with patch.object(desk, "_test_product", fixture):
            self.assertTrue(desk.inspect_product())
