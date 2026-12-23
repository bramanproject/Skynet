"""Audit 26. Check a local rehearsal checkpoint without controlling a browser."""
from .release_form import advance


_FIELDS = {
    "track": str, "duet": bool, "enabled": bool, "required": bool, "guest": str,
    "screen": str, "previews": int, "sent": bool, "readback": str,
}


def resume(state, *, duet, confirmed, pending):
    """Describe one remaining step of the fixed demo, or None after verified return.

    The caller owns the rehearsal mode and ordered tuple of completed controls.
    Keep pending set from before an action until its result has been checked.
    For preview this includes verifying the child card and returning to the editor.
    Never reconstruct the journal from page content.
    """
    if pending is not False or type(duet) is not bool or type(confirmed) is not tuple:
        raise ValueError("Uncertain rehearsal progress")
    order = ("track", "duet", "guest", "preview") if duet else ("track", "preview")
    if (len(confirmed) > len(order) or any(type(key) is not str for key in confirmed)
            or confirmed != order[:len(confirmed)]):
        raise ValueError("Unexpected checkpoint")
    if (type(state) is not dict or state.keys() != _FIELDS.keys()
            or any(type(state[key]) is not kind for key, kind in _FIELDS.items())
            or state["screen"] != "edit"):
        raise ValueError("Expected the rehearsal editor")

    step = advance(state, duet)
    expected = order[len(confirmed)] if len(confirmed) < len(order) else None
    if (step[0] if step else None) != expected:
        raise ValueError("Checkpoint does not match the editor")
    return step
