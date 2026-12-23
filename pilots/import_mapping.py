"""Audit 22/26. Rehearse a two-selector CRM import without submitting."""
from skynet_runtime.skill_cycle import ALIAS


_KEYS = frozenset(map(str, range(1, 33)))


def _inspect(state):
    if type(state) is not dict or state.keys() != {"email", "amount", "preview"}:
        raise ValueError("Unexpected editor")
    labels, targets, selected, steps = {}, {}, {}, []
    for field in ("email", "amount"):
        control = state[field]
        if (type(control) is not dict or control.keys() != {"options", "selected"}
                or type(control["options"]) is not list
                or not 2 <= len(control["options"]) <= 32):
            raise ValueError("Unexpected selector")
        names = {}
        for pos, option in enumerate(control["options"], 1):
            if type(option) is not list or len(option) != 3:
                raise ValueError("Invalid option")
            key, label, enabled = option
            if (type(key) is not str or key not in _KEYS
                    or key in names or type(label) is not str or not 1 <= len(label) <= 80
                    or not label.strip() or type(enabled) is not bool):
                raise ValueError("Invalid column")
            word = label.strip().casefold()
            names[key] = ALIAS.get(word, word)
            if names[key] == field:
                if field in targets or not enabled:
                    raise ValueError("Ambiguous or unavailable column")
                targets[field] = key
                if control["selected"] == "":
                    steps.append((field, pos))
        if (field not in targets or type(control["selected"]) is not str
                or control["selected"] not in ("", targets[field])):
            raise ValueError("Missing or conflicting mapping")
        selected[field] = control["selected"]
        if labels and names != labels:
            raise ValueError("Selectors disagree")
        labels = names
    return labels, targets, selected, steps


def rehearse(read, choose):
    """Use only the two local selectors. Option zero is the blank placeholder."""
    original = progress = None
    for _ in range(3):
        state = read()
        labels, targets, selected, steps = _inspect(state)
        if original is None:
            original = labels
        elif labels != original or selected != progress:
            raise ValueError("Unexpected change after selection")
        if not steps:
            if state["preview"] != [targets["email"], targets["amount"]]:
                raise ValueError("Preview mismatch")
            return int(targets["email"]), int(targets["amount"])
        if state["preview"] != []:
            raise ValueError("Stale preview")
        field, position = steps[0]
        progress = dict(selected, **{field: targets[field]})
        choose(field, position)
    raise ValueError("Unconfirmed selection")
