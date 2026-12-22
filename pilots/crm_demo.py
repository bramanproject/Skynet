"""Audit 66. Demonstrate a CRM import check from anonymous row constraints."""
from .crm_audit import MAX_ROWS, audit


def _numbers(values, count):
    if (type(values) not in (tuple, list) or len(values) > count
            or any(type(n) is not int or not 1 <= n <= count for n in values)
            or len(set(values)) != len(values)):
        raise ValueError("Invalid demo positions")
    return set(values)


def demonstrate(count, *, repeats=(), malformed=(), missing_amount=(), invalid_amount=()):
    """Return only verified row flags. Positions start at one, excluding the header."""
    if (type(count) is not int or not 1 <= count <= MAX_ROWS
            or type(repeats) not in (list, tuple) or len(repeats) > count // 2):
        raise ValueError("Invalid demo size")
    bad = _numbers(malformed, count)
    empty = _numbers(missing_amount, count)
    invalid = _numbers(invalid_amount, count)
    if empty & invalid:
        raise ValueError("Conflicting amount requirements")

    aliases = {}
    for group in repeats:
        members = _numbers(group, count)
        if len(members) < 2 or members & bad or not members.isdisjoint(aliases):
            raise ValueError("Conflicting duplicate requirements")
        first = min(members)
        aliases.update(dict.fromkeys(members, first))

    rows = ["email;amount"]
    expected = ["record;checks"]
    for i in range(1, count + 1):
        key = aliases.get(i, i)
        email = "invalid" if i in bad else f"demo{key}@example.test"
        if key != i:
            email = email.upper()
        amount = "" if i in empty else "0" if i in invalid else "1.25"
        rows.append(f"{email};{amount}")
        flags = [label for positions, label in (
            (bad, "email_format"), (empty, "amount_missing"),
            (invalid, "amount_invalid"), (aliases, "email_repeated")
        ) if i in positions]
        expected.append(f"{i};{'|'.join(flags) or 'ok'}")

    report = audit("\n".join(rows).encode("ascii"))
    if report != "\n".join(expected) + "\n":
        raise ValueError("Demo mismatch")
    return report
