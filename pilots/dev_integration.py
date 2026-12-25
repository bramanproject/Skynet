"""A trusted runner may integrate *only* exact reproductions of a guard repair.

Run from a trusted installation, never from the PR checkout. The caller owns
a durable SQLite journal, an exclusive dev writer, authenticated GitHub state
and the blind review transport. No credentials or permissions come from the PR.
"""
from dataclasses import dataclass
import re

from .claude_review import MODEL, RailwayReviewer
from .repair_scan import _git
from .repair_tree import stage
from .review_dispatch import dispatch
from .review_pair import ReviewPlan

REPO = "bramanproject/Skynet"
JOBS = frozenset(("python-tests", "container-smoke"))


@dataclass(frozen=True)
class Snapshot:
    repo: str
    target: str
    base: str
    head: str
    number: int
    run: int
    tested: str
    passed: frozenset
    skipped: int
    ready: bool


def _validate(s):
    if (type(s) is not Snapshot or s.repo != REPO or s.target != "dev"
            or not all(type(v) is str and re.fullmatch("[0-9a-f]{40}", v)
                       for v in (s.base, s.head, s.tested))
            or not all(type(v) is int and v > 0 for v in (s.number, s.run))
            or s.head != s.tested or s.head == s.base or s.ready is not True
            or type(s.skipped) is not int or s.skipped != 0 or s.passed != JOBS):
        raise ValueError("Need a clean, current dev PR and both successful jobs")


def _tree(root, sha):
    if _git(root, "cat-file", "-t", sha) != b"commit\n":
        raise ValueError("Missing commit")
    return _git(root, "rev-parse", sha + "^{tree}").decode().strip()


def integrate(root, journal, reviews, *, snapshot, send, merge, lookup=None):
    """snapshot reads one same-repo PR under the writer lock, including stops.
    merge must recheck both tips, use expected_head_sha, and return the merge SHA.
    A missing receipt requires reconciliation, never an automatic resubmission.
    """
    s = snapshot()
    _validate(s)
    if not journal.execute("PRAGMA database_list").fetchone()[2] or journal.in_transaction:
        raise ValueError("Dedicated durable journal required")
    with journal:
        journal.execute("CREATE TABLE IF NOT EXISTS dev_attempts(head TEXT PRIMARY KEY,"
                        "base TEXT, pr INTEGER, run INTEGER, receipt TEXT)")
    def current():
        if snapshot() != s:
            raise ValueError("PR, policy or checks changed")
        return s.head

    if journal.execute("SELECT 1 FROM dev_attempts WHERE head=?", (s.head,)).fetchone():
        return "reconcile"
    if _git(root, "rev-list", "--parents", "-1", s.head).decode().split() != [s.head, s.base]:
        raise ValueError("Require one commit directly on dev")
    staged = stage(root, _tree(root, s.base))
    if not staged.count or staged.tree != _tree(root, s.head):
        raise ValueError("PR must equal the complete independently rebuilt tree")
    items = {k: "\n".join(pair[i] for pair in staged.pairs)
             for i, k in enumerate(("before", "after"))}
    rule = ("Each Python predicate rejects invalid inputs when true. Accept positive "
            "integers within the stated bound. Reject booleans. Check every line.")
    adapter = getattr(send, "__self__", None)
    reviewer = MODEL if isinstance(adapter, RailwayReviewer) else "deepseek-flash"
    if isinstance(adapter, RailwayReviewer):
        lookup = adapter.lookup
    response = dispatch(reviews, s.head, rule, items, ReviewPlan(1, 2, 0, 0),
                        {1: "skynet-static", 2: reviewer},
                        send=send, lookup=lookup, current_sha=current)
    if response["status"] != "reviewed":
        return response["status"]
    if response["decisions"] != {"before": False, "after": True}:
        return "blocked"
    current()
    with journal:
        claimed = journal.execute("INSERT OR IGNORE INTO dev_attempts VALUES (?,?,?,?,NULL)",
                                  (s.head, s.base, s.number, s.run)).rowcount
    if claimed != 1:
        return "reconcile"
    current()
    receipt = merge(s)
    if type(receipt) is not str or not re.fullmatch("[0-9a-f]{40}", receipt):
        return "reconcile"
    with journal:
        journal.execute("UPDATE dev_attempts SET receipt=? WHERE head=?", (receipt, s.head))
    return "verify-merge"
