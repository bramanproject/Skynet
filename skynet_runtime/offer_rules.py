"""Four-bit offer rules. Neither code from a model nor listing text is executed."""
from functools import reduce
from operator import and_

BITS = {"duplicate": 1, "email": 2, "missing": 4, "amount": 8}
_ORDER = {
    "CRM": ("duplicate", "email", "missing", "amount"),
    "Таблицы": ("missing", "amount", "duplicate", "email"),
}
_CHECKS = {
    "duplicate": ("В отчёте отмечены все строки с повтором адреса, записи не объединены.",
                  "The report flags all rows with repeated email addresses without merging records."),
    "email": ("В отчёте перечислены номера строк с ошибкой формата почты без самих адресов.",
              "The report lists row numbers with invalid email formats without exposing addresses."),
    "missing": ("Пустые суммы отмечены отдельно, нулевая сумма не считается пропуском.",
                "The report distinguishes a blank amount from a zero amount."),
    "amount": ("В отчёте указаны номера строк с неверным форматом суммы. Исходные суммы сохранены.",
               "The report identifies rows with invalid amount formats and preserves the original amounts."),
}


def _order(topic):
    if type(topic) is not str or topic not in _ORDER:
        raise ValueError("Invalid offer topic")
    return _ORDER[topic]


def specification(topic):
    priority = ", ".join(_order(topic))
    return ("First match over [required_mask, forbidden_mask, label] rules. "
            "All required bits must be set and all forbidden bits clear. Masks are integers 0..15, "
            "disjoint within a rule. Use at most 12 rules. Fallback label generic. "
            "Input bits: duplicate=1, email=2, missing=4, amount=8. "
            "Return the first applicable label in this priority order: " + priority + ". "
            "Each label needs its own bit. duplicate also requires email, missing also requires amount.")


def cases(topic):
    """Acceptance matrix, including inconsistent combinations from legacy snapshots."""
    priority = _order(topic)
    result = []
    for mask in range(16):
        flags = {name for name, bit in BITS.items() if bit & mask}
        if "email" not in flags:
            flags.discard("duplicate")
        if "amount" not in flags:
            flags.discard("missing")
        result.append((mask, next((k for k in priority if k in flags), "generic")))
    return result


def _valid_mask(value):
    return type(value) is int and 0 <= value <= 15


def validate(topic, program):
    labels = _order(topic) + ("generic",)
    if type(program) is not list or len(program) > 12:
        raise ValueError("Invalid rule program")
    result = []
    for rule in program:
        if type(rule) is not list or len(rule) != 3:
            raise ValueError("Expected a rule triple")
        need, exclude, label = rule
        if (not _valid_mask(need) or not _valid_mask(exclude) or need & exclude
                or type(label) is not str or label not in labels):
            raise ValueError("Invalid rule")
        result.append([need, exclude, label])
    return result


def _match(program, mask):
    for need, exclude, label in program:
        if mask & need == need and not mask & exclude:
            return label
    return "generic"


def dispatch(topic, program, mask):
    if not _valid_mask(mask):
        raise ValueError("Invalid input mask")
    return _match(validate(topic, program), mask)


def evaluate(topic, program):
    rules = validate(topic, program)
    return sum(_match(rules, mask) == expected for mask, expected in cases(topic))


def synthesize(topic):
    """Local calibration only. Infer common positive bits from each label's examples."""
    rows = cases(topic)
    program = [[reduce(and_, (mask for mask, example in rows if example == label)), 0, label]
               for label in _order(topic)]
    if evaluate(topic, program) != len(rows):
        raise ValueError("Calibration failed")
    return program


def criterion(topic, program, signals, english):
    """Only locally written acceptance checks may be rendered to the owner."""
    if (type(signals) is not list or not 1 <= len(signals) <= len(BITS)
            or any(type(k) is not str or k not in BITS for k in signals)
            or len(signals) != len(set(signals))):
        return ""
    rules = validate(topic, program)
    if evaluate(topic, rules) != 16:
        return ""
    label = dispatch(topic, rules, sum(BITS[k] for k in signals))
    if label == "generic":
        return ""
    prefix = "Acceptance check · " if english else "Критерий приёмки · "
    from .offer_samples import compile_sample
    sample = compile_sample(topic,program,sum(BITS[k] for k in signals))
    size = len(sample["rows"])
    detail = (f" Tested on {size} synthetic CSV rows." if english
              else f" Проверено на вымышленных строках CSV · {size}.")
    return prefix + _CHECKS[label][int(english)] + detail
