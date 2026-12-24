"""Plan backwards from required results. No tool names from messages or models."""
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Goal:
    result: str
    priority: int = 0
    value: int = 1
    urgency: int = 0


def expand(goals, graph):
    """Deduplicate shared dependencies and reject an unbounded or cyclic recipe."""
    order, path = {}, set()

    def visit(name):
        if name in order:
            return
        if name in path or name not in graph or len(path) >= 32 or len(order)+len(path) >= 128:
            raise ValueError("Invalid dependency")
        parents = graph[name]
        # A later goal or a retry must see the same dependencies.
        if iter(parents) is parents:
            raise ValueError("Expected reusable dependencies")
        path.add(name)
        visited = []
        for parent in parents:
            visit(parent)
            visited.append(parent)
        path.remove(name)
        order[name] = tuple(visited)

    for goal in goals:
        visit(goal.result)
    return order


def choose(goals, graph, states, costs):
    """Only reachable, ready work. Priority dominates benefit per remaining cost."""
    choices = {}
    for goal in goals:
        steps = expand([goal],graph)
        if any(states.get(key) in ("blocked","held") for key in steps):
            continue
        pending = [k for k in steps if states.get(k) != "done"]
        if not pending:
            continue
        cost = sum(max(1,costs.get(k,1)) for k in pending)
        rank = (goal.priority, -Fraction(goal.value + goal.urgency,cost))
        for key in pending:
            if key not in states and all(states.get(p)=="done" for p in steps[key]):
                choices[key] = min(rank, choices.get(key,rank))
    return min(choices,key=choices.get) if choices else None
