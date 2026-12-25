"""Reuse successful local checks without transferring data or authority.

Only fixed step/check names leave the original job. The destination supplies its
own trusted, local handlers and readback for the new input. Keep the destination
cursor separately. Pass the number of results that should already exist, even
after an interrupted verification. A missing or ambiguous result stops replay
for reconciliation. No network, retries or external side effects here.
"""
import json


_ROUTES = (
    (("reproduce", "red"), ("build", "changed"), ("verify", "green"),
     ("review", "independent")),
    (("inspect", "schema"), ("transform", "converted"), ("verify", "balanced")),
)


def _encode(route):
    return json.dumps(route, separators=(",", ":"))


def learn(events):
    """Extract a reusable sequence only from a complete, successful trace."""
    if type(events) is not list or len(events) not in (3, 4):
        raise ValueError("Incomplete history")
    path = []
    for item in events:
        if (type(item) is not tuple or len(item) != 3 or item[2] is not True
                or type(item[0]) is not str or type(item[1]) is not str):
            raise ValueError("Expected a successful checked step")
        path.append(item[:2])
    if tuple(path) not in _ROUTES:
        raise ValueError("Unknown order or check")
    return _encode(path)


def replay(recipe, *, allowed, perform, verify, start=0):
    """Recheck the completed prefix on this project before advancing."""
    if type(recipe) is not str or len(recipe) > 256:
        raise ValueError("Invalid recipe")
    # Exact encoding also rejects duplicate fields, extra parameters and notes.
    route = next((r for r in _ROUTES if _encode(r) == recipe), None)
    if route is None or type(start) is not int or not 0 <= start <= len(route):
        raise ValueError("Unknown recipe or cursor")
    if not all(callable(fn) for fn in (allowed, perform, verify)):
        raise ValueError("Local handlers required")
    for index, (step, check) in enumerate(route):
        if allowed(step) is not True:
            raise PermissionError("No current grant")
        if index < start:
            value = None
        else:
            value = perform(step)
            if value is None:
                raise RuntimeError("Unknown result")
        if allowed(step) is not True:
            raise PermissionError("Grant changed")
        if verify(check, value) is not True:
            raise RuntimeError("Unverified step")
    return len(route)
