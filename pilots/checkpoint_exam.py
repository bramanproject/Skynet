"""Blind schema-version exam. The trusted transport only receives synthetic predicates."""
from .review_dispatch import dispatch
from .review_pair import ReviewPlan

RULE = ("Python 3. Each expression returns True to reject invalid input. Accept exactly "
        "the JSON integer 1, with its original Python type after json.loads, and nothing else.")
ITEMS = {"base": "v != 1", "fixed": "type(v) is not int or v != 1"}


def examine(db, sha, current_sha, send, *, recover=None, lookup=None):
    receipt = dispatch(db, sha, RULE, ITEMS, ReviewPlan(1, 2, 0, 0),
                       {1: "gpt", 2: "deepseek-flash"}, send=send, lookup=lookup,
                       current_sha=current_sha, recover=recover)
    if current_sha() != sha:
        raise ValueError("Revision moved")
    return receipt, receipt["status"] == "reviewed" and receipt["decisions"] == {
        "base": False, "fixed": True}
