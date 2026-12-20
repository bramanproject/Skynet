"""Render the standalone local audit tool with a fixed synthetic sample only."""
from pathlib import Path
import json
import re
from html.parser import HTMLParser

ROOT = Path(__file__).resolve().parent


class ProductPage(HTMLParser):
    """Fast structural checks before the workshop accepts a new local build."""

    def __init__(self):
        super().__init__()
        self.ids = {}
        self.destinations = set()
        self.buttons = set()
        self.headings = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        name = attrs.get("id")
        if name:
            if name in self.ids:
                raise ValueError("Duplicate element ID")
            self.ids[name] = tag
        if tag == "h1":
            self.headings += 1
        if tag in ("a", "use"):
            href = attrs.get("href") or ""
            if not href.startswith("#") or len(href)<2:
                raise ValueError("Expected local destination")
            self.destinations.add(href[1:])
        if tag == "button":
            if not name:
                raise ValueError("Unnamed action")
            self.buttons.add(name)
        if name=="results" and "hidden" not in attrs:
            raise ValueError("Unexpected report before input")


def validate(template):
    page = ProductPage()
    page.feed(template)
    page.close()
    if page.headings != 1 or page.destinations - page.ids.keys():
        raise ValueError("Broken page navigation")
    required = {"file":"input", "paste":"textarea", "results":"div",
                "demo":"button", "download":"button", "run":"button"}
    if any(page.ids.get(key)!=tag for key,tag in required.items()):
        raise ValueError("Missing audit control")
    script = template.partition("<script>")[2].partition("</script>")[0]
    bindings = set(re.findall(r'el\("([a-zA-Z0-9_-]+)"\)\.onclick\s*=',script))
    targets = set(re.findall(r'el\("([a-zA-Z0-9_-]+)"\)',script))
    if page.buttons - bindings or targets - page.ids.keys():
        raise ValueError("Unbound product action")


def render():
    sample = (ROOT/"crm_example.csv").read_text(encoding="utf-8")
    template = (ROOT/"crm_product.html.in").read_text(encoding="utf-8")
    if template.count("__SAMPLE__") != 1:
        raise ValueError("Template missing sample slot")
    validate(template)
    return template.replace("__SAMPLE__", json.dumps(sample).replace("<", r"\u003c"))


if __name__ == "__main__":
    print(render())
