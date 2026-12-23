"""Transport for reviewed Telegram plan changes after a future main cutover.

A retry inspects the existing proposal. No merge, ref update, force push,
branch deletion, manual workflow dispatch or entry in the active queue here.
"""
import json
import re

from . import owner_plan as plan
from .director_core import _REPO, installed_revision

ROOT = "/repos/" + _REPO
REQUIRED_CHECKS = {"python-tests", "container-smoke"}


def _policy(rules):
    kinds = {r["type"] for r in rules}
    if not {"pull_request", "deletion", "non_fast_forward", "required_status_checks"} <= kinds:
        raise ValueError
    checks, = [r["parameters"] for r in rules if r["type"] == "required_status_checks"]
    actions = {c["context"] for c in checks["required_status_checks"] if c["integration_id"] == 15368}
    if checks["strict_required_status_checks_policy"] is not True or not REQUIRED_CHECKS <= actions:
        raise ValueError


def _protected_main():
    # The branch summary may omit ruleset checks. Verify effective rules and
    # their source together. An unreadable bypass list is not an empty list.
    active = plan._request("GET", ROOT + "/rules/branches/main")
    ids = {r["ruleset_id"] for r in active if r["type"] == "required_status_checks"
           and r["ruleset_source_type"] == "Repository" and r["ruleset_source"] == _REPO}
    rule_id, = ids
    if type(rule_id) is not int or rule_id <= 0:
        raise ValueError
    _policy([r for r in active if r["ruleset_id"] == rule_id])
    ruleset = plan._request("GET", ROOT + "/rulesets/" + str(rule_id))
    if (ruleset["id"] != rule_id or ruleset["source_type"] != "Repository" or ruleset["source"] != _REPO
            or ruleset["target"] != "branch" or ruleset["enforcement"] != "active" or ruleset["bypass_actors"] != []):
        raise ValueError
    _policy(ruleset["rules"])


def head(*, protected=False):
    if protected:
        _protected_main()
    row = plan._request("GET", ROOT + "/branches/main")
    sha = row["commit"]["sha"]
    if row["name"] != "main" or not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError
    if protected and row.get("protected") is not True:
        raise ValueError
    return sha


def _proposal_ref(row, branch):
    sha = row["object"]["sha"]
    if (row["ref"] != "refs/heads/" + branch or row["object"]["type"] != "commit"
            or not re.fullmatch("[0-9a-f]{40}", sha)):
        raise ValueError
    return sha


def _check_commit(sha, base, expected):
    row = plan._request("GET", ROOT + "/commits/" + sha)
    if (row["sha"] != sha or [p["sha"] for p in row["parents"]] != [base]
            or [(f["filename"], f["status"]) for f in row["files"]] != [(plan.PATH, "modified")]):
        raise ValueError
    if plan._request("GET", ROOT + "/contents/" + plan.PATH + "?ref=" + sha) != expected:
        raise ValueError


def _pending(pr, branch, sha, base):
    for side, ref, oid in (("base", "main", base), ("head", branch, sha)):
        edge = pr[side]
        if (edge["repo"]["full_name"], edge["ref"], edge["sha"]) != (_REPO, ref, oid):
            raise ValueError
    if pr["state"] != "open" or type(pr["number"]) is not int or pr["number"] <= 0:
        raise ValueError
    return f"Предложение в PR №{pr['number']}. В плане появится только после слияния и синхронизации. /agenda"


def propose(store, owner, base, data, raw):
    """Reuse one work ref. Only an exact match may resume a pending draft."""
    branch = plan.PLAN_BRANCH
    ref = ROOT + "/git/ref/heads/" + branch

    def guard():
        if (not plan._private_repo() or head(protected=True) != base
                or not plan.main_connected() or installed_revision() != base
                or owner is None or store.is_paused() or not store.chat_access(owner)):
            raise ValueError

    if not plan._private_repo():
        return "Нужен приватный репозиторий. Поручение не отправлено."
    prs = plan._request("GET", ROOT + "/pulls?state=all&sort=created&direction=desc&per_page=1&head="
                        + _REPO.split("/")[0] + ":" + branch)
    if not isinstance(prs, list) or len(prs) > 1:
        raise ValueError
    merged_head = None
    if prs and prs[0]["state"] != "open":
        last = prs[0]
        if (last["state"] != "closed" or not last.get("merged_at") or last["base"]["ref"] != "main"
                or last["base"]["repo"]["full_name"] != _REPO or last["head"]["ref"] != branch
                or last["head"]["repo"]["full_name"] != _REPO):
            raise ValueError
        merged_head = last["head"]["sha"]
        if not re.fullmatch("[0-9a-f]{40}", merged_head):
            raise ValueError
        prs = []
    try:
        row = plan._request("GET", ref)
    except plan.MissingRef:
        if prs:
            raise ValueError
        guard()
        row = plan._request("POST", ROOT + "/git/refs",
                            json.dumps(dict(ref="refs/heads/" + branch, sha=base)).encode())
        if _proposal_ref(row, branch) != base:
            raise ValueError
    sha = _proposal_ref(row, branch)
    if sha == merged_head:
        raise ValueError
    if sha == base:
        if prs:
            raise ValueError
        guard()
        sha = plan._commit(branch, base, raw, store=store, owner=owner)
    _check_commit(sha, base, data)
    if prs:
        guard()
        return _pending(prs[0], branch, sha, base)
    if _proposal_ref(plan._request("GET", ref), branch) != sha:
        raise ValueError
    guard()
    proposal = dict(head=branch, base="main", draft=True, title="Согласованное дополнение к плану")
    pr = plan._request("POST", ROOT + "/pulls", json.dumps(proposal).encode())
    return _pending(pr, branch, sha, base)
