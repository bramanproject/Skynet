"""Audit 67. Rebuild a local draft queue from synthetic CRM cards and briefs.

Each brief contains only a set of requested checks and estimated minutes.
Positions are one-based in this snapshot. No recipients, approvals or dispatch.
"""
from dataclasses import dataclass
import re

from .crm_demo import demonstrate
from .opportunity_fit import assess


QUESTIONS = {
    "duplicates": "Как отличить повторную сделку от дубля при совпадении почты?",
    "contacts": "Какой формат адресов принимает ваша CRM?",
    "amounts": "Как при импорте отличать пустую сумму от нулевой?",
}


@dataclass(frozen=True)
class Brief:
    checks: frozenset[str]
    minutes: int


@dataclass(frozen=True)
class Draft:
    position: int
    text: str
    sample: str


def _draft(position, checks):
    report = demonstrate(
        6, repeats=((1, 4),) if "duplicates" in checks else (),
        malformed=(2,) if "contacts" in checks else (),
        missing_amount=(4,) if "amounts" in checks else (),
        invalid_amount=(5,) if "amounts" in checks else (),
    )
    flagged = [line.split(";")[0] for line in report.splitlines()[1:]
               if not line.endswith(";ok")]
    questions = " ".join(question for name, question in QUESTIONS.items() if name in checks)
    details = []
    if "duplicates" in checks:
        details.append("В строках 1 и 4 совпадает почта.")
    if "contacts" in checks:
        details.append("В строке 2 нарушен формат адреса.")
    if "amounts" in checks:
        details.append("В строке 4 сумма пропущена, а в строке 5 указано нулевое значение.")
    text = ("Здравствуйте! Для сверки перед импортом предлагаю список номеров строк "
            "с причинами замечаний без изменения записей. В учебной таблице из шести "
            "строк нужно сверить позиции " + ", ".join(flagged) + ". "
            + " ".join(details) + " " + questions)
    return Draft(position, text, report)


def review_queue(cards, briefs, *, available, as_of):
    """One current snapshot, not an incremental merge. Time is per opportunity.

    Duplicate identities and obsolete or unsupported cards are withheld.
    No listing text, IDs or contact data are copied to the output.
    """
    if (type(cards) not in (tuple, list) or len(cards) > 500 or type(briefs) is not dict
            or type(available) is not int or available < 0
            or type(as_of) is not int or as_of <= 0):
        raise ValueError("Invalid snapshot")
    seen, repeated = set(), set()
    for card in cards:
        key = card.get("key") if type(card) is dict else None
        if type(key) is not str or not re.fullmatch("[a-f0-9]{64}", key):
            raise ValueError("Invalid card key")
        if key in seen:
            repeated.add(key)
        seen.add(key)

    drafts, held = [], []
    for pos, card in enumerate(cards, 1):
        key = card["key"]
        brief = briefs.get(key)
        sources = card.get("sources")
        if key in repeated:
            held.append((pos, "duplicate_key"))
            continue
        if (card.get("topic") != "CRM" or card.get("state") != "candidate"
                or type(sources) is not dict):
            held.append((pos, "unavailable"))
            continue
        source = next((s for s, status in sources.items()
                       if type(s) is str and s.strip() and status == "fresh"), None)
        if not source:
            held.append((pos, "unavailable"))
            continue
        if (type(brief) is not Brief or type(brief.checks) is not frozenset
                or not brief.checks or not brief.checks <= QUESTIONS.keys()):
            held.append((pos, "unsupported_brief"))
            continue
        fit = assess(card=card, source=source, required=brief.checks,
                     demonstrated=set(QUESTIONS), minutes=brief.minutes,
                     available=available, history=(), as_of=as_of)
        if fit["fit"] != "feasible":
            held.append((pos, fit["fit"]))
            continue
        try:
            drafts.append(_draft(pos, brief.checks))
        except ValueError:
            held.append((pos, "demo_failed"))
    return tuple(drafts), tuple(held)
