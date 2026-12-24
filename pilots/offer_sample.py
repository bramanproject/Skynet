"""Build the offline demonstration in a disposable project. No external inputs."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from .offer_delivery import Brief, prepare, snapshot
from .project_files import ProjectFiles


def sample():
    """A fictional 28-record CRM export, two repeat groups and three amount errors."""
    rows = ["Код;Итого;Адрес"]
    for row in range(1, 29):
        key = {7: 2, 25: 24}.get(row, row)
        address = {5: "missing_domain", 9: ""}.get(row, f"demo{key}@example.test")
        amount = {7: "-1", 12: "", 25: "0"}.get(row, "12,50")
        rows.append(f"{row:03};{amount};{address}")
    terms = dict(currency="RUB", records=28, base=99500, rate=1255, total=134640,
                 hours=24, revisions=1, revision=2)
    brief = Brief("table.csv", "terms.json", ("Адрес", "Код", "Итого"),
                  "Адрес", "Итого", 135000, 24, 1, 2, covers=(960, 1280, 1920))
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        (root / "demo").mkdir(mode=0o700)
        actor = ("worker", "demo")
        store = ProjectFiles(root, {actor: {"read", "create"}})
        store.create(*actor, brief.table, "\n".join(rows).encode())
        store.create(*actor, brief.quote, json.dumps(terms).encode())
        pin = snapshot(store, *actor, brief)
        result = prepare(store, *actor, brief, pin)
        if (result["records"], result["flagged"], result["total"]) != (28, 7, 134640):
            raise ValueError("Unexpected demonstration result")
        return store.read(*actor, result["output"])


if __name__ == "__main__":
    if sys.stdout.isatty() or len(sys.argv) != 1:
        raise SystemExit("Redirect the demonstration ZIP to a new file")
    sys.stdout.buffer.write(sample())
