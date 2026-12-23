"""Break a local CRM correction review into independent checks.

Input snapshots are synthetic. Only row numbers and fixed codes leave this
function. A waiting task defers work, never approves a change. Recompute the
plan on each new snapshot; positions are specific to that snapshot.
"""
from skynet_runtime.goal_planner import Goal, choose, expand
from .crm_recheck import _snapshot, compare


def plan(before, after, *, waiting=()):
    """Return membership, field, duplicate and replacement checks.

    Removed positions refer to the first file. Field checks and duplicate
    groups refer to the second. Verification pairs contain both positions,
    changed fields and flags that disappeared, including indirect changes.
    """
    diff = compare(before, after)
    tasks = {}
    if diff["removed"] or diff["added"]:
        tasks["membership"] = {"removed": diff["removed"], "added": diff["added"]}

    # The diff describes matched IDs only. Scan the complete second snapshot
    # to include newly inserted rows and group repeats by normalized address.
    groups = {}
    contacts, amounts = [], []
    for pos, address, _, flags in _snapshot(after).values():
        for flag in sorted(flags):
            if flag == "email_repeated":
                groups.setdefault(address, []).append(pos)
            elif flag.startswith("email_"):
                contacts.append((pos, flag))
            elif flag.startswith("amount_"):
                amounts.append((pos, flag))
    if contacts:
        tasks["contacts"] = contacts
    if amounts:
        tasks["amounts"] = amounts
    if groups:
        tasks["duplicates"] = [tuple(group) for group in groups.values()]

    requires = {name: () for name in tasks}
    verify = [(row["before"], row["after"], tuple(row["fields"]), tuple(row["cleared"]))
              for row in diff["changes"] if row["fields"] or row["cleared"]]
    if verify:
        requires["verify"] = tuple(tasks)
        tasks["verify"] = verify

    if (type(waiting) not in (tuple, list) or len(waiting) > len(tasks)
            or any(type(name) is not str or name not in tasks for name in waiting)
            or len(set(waiting)) != len(waiting)):
        raise ValueError("Expected distinct current task names")

    # Each preliminary review is a goal in its own right. A held branch
    # therefore cannot stall unrelated checks, even if verification waits.
    goals = [Goal(name, priority=i) for i, name in enumerate(tasks)]
    graph = expand(goals, requires)
    action = choose(goals, graph, dict.fromkeys(waiting, "held"), {})
    return {"tasks": tasks, "requires": graph, "next": action}
