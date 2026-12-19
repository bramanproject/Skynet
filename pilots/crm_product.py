"""Render the standalone local audit tool with a fixed synthetic sample only."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent


def render():
    sample = (ROOT/"crm_example.csv").read_text(encoding="utf-8")
    template = (ROOT/"crm_product.html.in").read_text(encoding="utf-8")
    if template.count("__SAMPLE__") != 1:
        raise ValueError("Template missing sample slot")
    return template.replace("__SAMPLE__", json.dumps(sample).replace("<", r"\u003c"))


if __name__ == "__main__":
    print(render())
