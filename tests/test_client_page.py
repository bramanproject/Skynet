"""A client gets a single read-only projection, with no embedded control surface."""
from html.parser import HTMLParser
import unittest

from pilots.client_page import render


def event(kind, version=0, text=""):
    return dict(kind=kind, version=version, text=text)


VIEW = dict(state="accepted", price=134640, version=2, remaining=0, history=(
    event("client", text="Проверить таблицу"),
    event("team", text="Файл получен"),
    event("delivery", 1), event("revise", 1, "Уточните повторы"),
    event("delivery", 2), event("accept", 2)))


class Inspect(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.tags, self.data = [], []
        self.feed(page)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, text):
        self.data.append(text)


class ClientPage(unittest.TestCase):
    def test_chronology_draft_prices_and_states(self):
        page = render(VIEW)
        self.assertEqual(page, render(VIEW))
        self.assertIn("Демонстрация", page)
        self.assertIn("1 346,40 ₽", page)
        self.assertIn("Результат принят", page)
        self.assertLess(page.index("Проверить таблицу"), page.index("Файл получен"))
        self.assertLess(page.index("Файл получен"), page.index("Уточните повторы"))
        self.assertEqual(page.count("<li>"), 6)
        for state, wording in (("working", "В работе"), ("review", "На проверке"),
                               ("revision", "На доработке")):
            with self.subTest(state=state):
                working = state == "working"
                shown = render(VIEW | dict(state=state, price=1, version=0 if working else 1,
                                           history=() if working else VIEW["history"][:3]))
                self.assertIn("0,01 ₽", shown)
                self.assertIn(wording, shown)
                if working:
                    self.assertIn("Событий пока нет", shown)
                    self.assertNotIn("Версия 0", shown)

    def test_messages_stay_text_and_no_actions_or_network(self):
        message = """<img src=x onerror="probe"> & '</style><script>x</script>"""
        page = render(VIEW | dict(history=(event("client", text=message),)))
        seen = Inspect(page)
        self.assertIn(message, seen.data)
        self.assertNotIn(message, page)
        self.assertIn("default-src 'none'", page)
        self.assertIn("form-action 'none'", page)
        self.assertIn("base-uri 'none'", page)
        for tag, attrs in seen.tags:
            self.assertNotIn(tag, {"script", "img", "a", "form", "button", "iframe", "link"})
            self.assertFalse(set(attrs) & {"href", "src", "action"})
            self.assertFalse(any(key.startswith("on") for key in attrs))

    def test_strict_public_schema(self):
        for changes in (dict(owner="hidden"), dict(price=True), dict(price=0), dict(version=-1),
                        dict(remaining=10), dict(state="owner"), dict(history=[]),
                        dict(history=(event("client") | {"internal": True},)),
                        dict(history=(event("owner"),)), dict(history=(event("delivery", 2, "secret"),)),
                        dict(history=(event("client", True),)), dict(history=(event("team", text=5),)),
                        dict(history=(event("client", text="broken\ud800"),))):
            with self.subTest(fields=changes.keys()), self.assertRaises(ValueError):
                render(VIEW | changes)

    def test_only_latest_200_and_explicit_notice(self):
        history = tuple(event("team", text=f"line-{n:04d}") for n in range(202))
        page = render(VIEW | dict(history=history))
        self.assertNotIn("line-0001", page)
        self.assertLess(page.index("line-0002"), page.index("line-0201"))
        self.assertIn("200 из 202", page)
        self.assertEqual(page.count("<li>"), 200)

    def test_chrome_layout_of_static_projection(self):
        import os
        from unittest.mock import patch
        from pilots import browser_desk

        if not browser_desk.driver() and os.getenv("RUNNER_OS") != "Linux":
            self.skipTest("Local ChromeDriver missing")

        # The measurement runs only in the driver's blank parent document.
        # The actual page is passed as data with its original restrictive CSP.
        measure = """
        const [html, width, done] = arguments;
        const frame = document.createElement('iframe');
        frame.width = width;
        frame.height = 1400;
        frame.onload = () => {
            const doc = frame.contentDocument;
            const root = doc.documentElement;
            const result = [root.scrollWidth <= root.clientWidth,
                            doc.querySelectorAll("li").length,
                            doc.querySelectorAll("a,script,button,img,form").length,
                            doc.querySelector("article").getBoundingClientRect().width <= width];
            frame.remove();
            done(result);
        };
        frame.srcdoc = html;
        document.body.appendChild(frame);
        """
        page = render(VIEW | dict(history=VIEW["history"] + (
            event("team", 2, "<img src=x>" + "Я" * 250),)))

        def inspect(call, element, folder):
            for width in (320, 390, 1024):
                result = call("POST", "/execute/async", {"script": measure, "args": [page, width]})
                self.assertEqual(result, [True, 7, 0, True], width)

        with patch.object(browser_desk, "_test_product", inspect):
            browser_desk.inspect_product()
