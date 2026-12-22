"""Audit 14. Compact reference-only history for synthetic project snapshots."""
from datetime import datetime
import re

from skynet_runtime.decision_lookup import _reference


def summarize(snapshots, owner, project):
    """Render explicit predecessor links, never inferring them from note text.

    The optional integer 'replaces' is local rehearsal metadata. Arrows record
    chronology only. No entry is selected, removed or used to grant permission.
    """
    if (type(snapshots) is not dict or type(owner) is not int or owner <= 0
            or type(project) is not str or not re.fullmatch(r"[a-zа-яё]{1,32}", project)):
        raise ValueError("Invalid project scope")
    rows = snapshots.get(f"project-memory:v1:{owner}:{project}", [])
    if type(rows) is not list or len(rows) > 10:
        raise ValueError("Invalid snapshot")

    seen = set()
    decisions = {}
    parents = {}
    for row in rows:
        ref = _reference(row) if type(row) is dict else None
        if not ref or ref["id"] in seen:
            raise ValueError("Invalid or duplicate reference")
        number = ref["id"]
        seen.add(number)
        if row.get("kind") not in ("решение", "результат", "факт", "гипотеза"):
            raise ValueError("Invalid note category")
        if row["kind"] == "решение":
            decisions[number] = datetime.fromisoformat(ref["created"])
        if "replaces" in row:
            parents[number] = row["replaces"]

    children = {number: [] for number in decisions}
    for number, parent in sorted(parents.items()):
        if (type(parent) is not int or parent not in decisions or number not in decisions
                or parent >= number or decisions[parent] > decisions[number]):
            raise ValueError("Invalid predecessor")
        children[parent].append(number)

    def history(number):
        label = f"№{number}"
        branches = children[number]
        if not branches:
            return label, number, False
        if len(branches) == 1:
            tail, newest, fork = history(branches[0])
            return f"{label} → {tail}", newest, fork
        paths = [history(child) for child in branches]
        variants = " | ".join(path[0] for path in paths)
        return f"{label} → ({variants})", max(path[1] for path in paths), True

    groups = [history(number) for number in decisions if number not in parents]
    groups.sort(key=lambda group: group[1], reverse=True)
    return tuple(("Сверить варианты · " if fork else "") + line for line, _, fork in groups)
