"""Navigation rehearsal for two fixed local pages in a disposable browser."""
from time import sleep


def visit(call, element, listing, card):
    """Stop on unexpected state. The caller disposes of the whole session on failure."""
    if (not listing.startswith("file:///") or not listing.endswith("/list.html")
            or card != listing[:-len("list.html")] + "card.html"):
        raise ValueError("Local fixture required")

    def require(condition):
        if not condition:
            raise RuntimeError("Unexpected rehearsal state")

    origin = call("GET", "/window")
    require(call("GET", "/window/handles") == [origin])
    require(call("GET", "/url") == listing)
    link = element("#open")
    require(call("GET", link + "/property/href") == card)
    query = element("#query")
    call("POST", query + "/value", {"text": "demo"})
    require(call("GET", query + "/property/value") == "demo")
    require(call("GET", link + "/property/href") == card)
    call("POST", link + "/click", {})

    verify_card(call, element, origin, listing, card, "017")
    require(call("GET", query + "/property/value") == "demo")
    return True


def verify_card(call, element, origin, listing, card, expected):
    """Check a single child of the local rehearsal, close only that child, then return."""
    if not listing.startswith("file:///") or card.split("?")[0] != listing.rsplit("/",1)[0]+"/card.html":
        raise ValueError("Local card required")

    def require(condition):
        if not condition:
            raise RuntimeError("Unexpected rehearsal state")

    for _ in range(40):
        handles = call("GET", "/window/handles")
        if handles != [origin]:
            break
        sleep(.05)
    require(len(handles) == 2 and origin in handles and len(set(handles)) == 2)
    child, = set(handles) - {origin}
    call("POST", "/window", {"handle": child})
    require(call("GET", "/window") == child)
    for _ in range(40):
        url = call("GET", "/url")
        if url != "about:blank":
            break
        sleep(.05)
    require(url == card)
    require(call("GET", element("#number") + "/text") == expected)
    require(call("GET", "/url") == card and call("GET", "/window") == child)
    require(set(call("GET", "/window/handles")) == {origin, child})
    require(call("DELETE", "/window") == [origin])
    call("POST", "/window", {"handle": origin})
    require(call("GET", "/window/handles") == [origin])
    require(call("GET", "/window") == origin and call("GET", "/url") == listing)
