"""Audits 11–12. Read-only view of scoped notes and one reproducible audit result."""
import re

from skynet_runtime import export_check, mission
from skynet_runtime.decision_lookup import _reference


def _notes(rows):
    if type(rows) is not list or len(rows) > 10:
        raise ValueError("Invalid memory snapshot")
    groups = {}
    seen = set()
    for row in rows:
        ref = _reference(row) if type(row) is dict else None
        if not ref or ref["id"] in seen or row.get("kind") not in (
                "факт", "гипотеза", "решение", "результат"):
            raise ValueError("Invalid memory reference")
        seen.add(ref["id"])
        groups.setdefault(row["kind"], []).append(ref["id"])
    return {kind: tuple(sorted(ids, reverse=True)) for kind, ids in groups.items()}


def _exports(work, version, revision):
    if type(work) is not dict:
        return {"state": "mismatch"}
    if "exports" not in work:
        return {"state": "missing"}
    proof = work["exports"]
    if type(proof) is not dict:
        return {"state": "mismatch"}
    # Match the dependency-free exports fingerprint in audit_work.cycle.
    stamp = mission.plan_version([version, revision, "exports", []]).hex()
    if proof.get("stamp") != stamp:
        return {"state": "stale"}
    if proof.get("state") == "blocked":
        return {"state": "blocked"}
    output = proof.get("output")
    if proof.get("state") != "done" or type(output) is not dict:
        return {"state": "mismatch"}
    try:
        # Fixed local fixtures only. No snapshot data enters the comparison.
        expected = export_check.verify()
    except (ValueError, ArithmeticError, RuntimeError):
        return {"state": "mismatch"}
    if output != expected or any(type(output[k]) is not type(v) for k, v in expected.items()):
        return {"state": "mismatch"}
    return {"state": "reproduced", "holdout_groups": expected["holdout_groups"]}


def project_view(snapshots, owner, project, *, version, revision):
    """Use decoded settings and a caller-supplied audit version and commit.

    References carry no note content. Only Skynet owns the audit workload.
    Reproduction is a local check, never evidence of a release or permission.
    """
    if (type(snapshots) is not dict or type(owner) is not int or owner <= 0
            or type(project) is not str or not re.fullmatch(r"[a-zа-яё]{1,32}", project)
            or type(version) is not str or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\.[0-9]+", version)
            or type(revision) is not str or not re.fullmatch(r"[a-f0-9]{40}", revision)):
        raise ValueError("Invalid project scope or revision")
    notes = _notes(snapshots.get(f"project-memory:v1:{owner}:{project}", []))
    exports = None
    if project == "skynet":
        exports = _exports(snapshots.get(f"audit-work:v1:{owner}", {}), version, revision)
    return {"notes": notes, "exports": exports}
