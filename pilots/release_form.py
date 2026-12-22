"""Audit 26. One step for a fixed synthetic release form. No browser or submission API."""


def advance(state, duet):
    """Return a fixed control and optional text. Stop on mismatch or lost input."""
    if type(duet) is not bool or state["sent"] is not False:
        raise ValueError("Unexpected release state")
    selected = state["duet"]
    count = state["previews"]
    if (type(selected) is not bool or state["enabled"] is not selected
            or state["required"] is not selected or (selected and not duet)
            or type(count) is not int or count not in (0, 1)
            or state["screen"] not in ("edit", "card")):
        raise ValueError("Unexpected form structure")

    guest = "Guest" if duet else ""
    if count:
        if (state["track"] != "Demo" or selected != duet or state["guest"] != guest
                or state["readback"] != "Demo/" + guest):
            raise ValueError("Preview or restored draft changed")
        return ("back", None) if state["screen"] == "card" else None

    if (state["screen"] != "edit" or state["readback"] != ""
            or state["track"] not in ("", "Demo")
            or state["guest"] not in ("", "Guest") or (state["guest"] and not selected)):
        raise ValueError("Refusing to overwrite")
    if not state["track"]:
        if selected:
            raise ValueError("Lost track")
        return "track", "Demo"
    if duet and not selected:
        return "duet", None
    if duet and not state["guest"]:
        return "guest", guest
    return "preview", None
