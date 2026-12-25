"""Blind review handoff for a single development receipt.

The controller fixes and screens the pair, authenticates both identities and
persists the returned checkpoint. Keep the dispatch database across restarts.
Only the transport sees the anonymous packet. The trusted local check takes
no arguments and tests the original pair without executing reviewer output.
"""
from copy import deepcopy

from .development_cycle import advance, digest
from .review_dispatch import dispatch
from .review_pair import ReviewPlan


def review_change(db, *, observe, token, author, reviewer, candidate, control,
                  criterion, send, reproduce, lookup=None, cancelled=False, handoff=False,
                  recover=None):
    """Resolve one review or return the pending/cancelled ticket without progress."""
    if (not callable(observe) or not callable(reproduce) or type(token) is not str
            or type(handoff) is not bool):
        raise ValueError("Expected a review receipt and trusted checks")

    previous = None

    def current():
        nonlocal previous
        facts = deepcopy(observe())
        if type(facts) is not dict or "event" in facts or facts.get("busy", False) is not False:
            raise ValueError("Invalid observations")
        action = advance(**facts)["action"]
        if action != "wait" and not (action == "reconcile" and recover is not None):
            raise ValueError("Review is not active")
        job = facts["state"]["active"]
        if job["head"] != facts["head"] or job["base"] != facts["base"]:
            raise ValueError("Changed review branch")
        ci = facts.get("ci")
        if (job["phase"] != "review" or job["token"] != token
                or type(ci) is not dict or ci.get("sha") != facts["head"]
                or ci.get("status") != "success" or type(ci.get("run")) is not int
                or ci["run"] <= 0 or ci["run"] != job["run"]):
            raise ValueError("Expected current review and successful CI")
        if previous:
            policy = facts["policy"]
            if (facts["now"] < previous["now"] or facts["state"] != previous["state"]
                    or facts["main"] != previous["main"] or policy["at"] < previous["policy"]["at"]
                    or policy != dict(previous["policy"], at=policy["at"])):
                raise ValueError("Changed review inputs")
        previous = facts
        return facts

    # Bind private item keys to this receipt. The reviewer sees random labels.
    keys = ("candidate_" + token, "control_" + token)
    items = {keys[0]: candidate, keys[1]: control}
    ticket = dispatch(db, current()["head"], criterion, items, ReviewPlan(1, 2, 0, 0),
                      {1: author, 2: reviewer}, send=send, lookup=lookup,
                      cancelled=cancelled, recover=recover, current_sha=lambda: current()["head"])
    facts = current()
    if cancelled or ticket["status"] != "reviewed":
        outcome = dict(action="cancelled" if cancelled else ticket["status"],
                       id=ticket["id"], state=facts["state"])
        if "recovery" in ticket:
            outcome["recovery"] = ticket["recovery"]
        return outcome

    checked = reproduce()
    if (type(checked) is not tuple or len(checked) != 2
            or any(type(value) is not bool for value in checked)
            or any(ticket["decisions"][key] is not value for key, value in zip(keys, checked))
            or checked == (True, True)):
        raise ValueError("Missing or inconclusive independent evidence")
    proof = digest([token, ticket["id"], checked])
    event = dict(token=token, proof=proof)
    if checked == (True, False):
        event.update(kind="verified", independent=True, reproduced=True, handoff=handoff)
    else:
        event.update(kind="failed", cause="regression")
    return advance(**current(), event=event)
