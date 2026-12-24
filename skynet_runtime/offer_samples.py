"""Both topics exercise only the email and amount fields in a synthetic CRM CSV."""
from . import offer_rules, work_probe


def compile_sample(topic, program, mask):
    """Run a local acceptance sample. Generic triggers have no actionable rows."""
    rules = offer_rules.validate(topic, program)
    if offer_rules.evaluate(topic, rules) != 16:
        raise ValueError("Incomplete offer rule coverage")
    label = offer_rules.dispatch(topic, rules, mask)
    if label == "generic":
        return {"label": label, "rows": []}

    # Exercise the priority check at both boundaries and keep valid controls.
    # Legacy masks may name duplicates or blanks without the relevant column.
    bits = offer_rules.BITS
    checks = []
    if mask & bits["email"]:
        checks.append("email")
        if mask & bits["duplicate"]:
            checks.extend(["duplicate", "duplicate"])
    if mask & bits["amount"]:
        checks.append("amount")
        if mask & bits["missing"]:
            checks.append("missing")
    rows = [label, "ok", *(case for case in checks if case != label), "ok", label]
    work_probe.verify(rows)
    return {"label": label, "rows": rows}
