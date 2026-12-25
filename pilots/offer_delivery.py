"""Local CRM sample for one scope, one source table and one quote.

The trusted controller supplies the brief and pins the exact pair of input
files. A snapshot is an integrity check. It grants no access or delivery.
"""
from concurrent.futures import CancelledError
from dataclasses import asdict, dataclass
from hashlib import sha256
import json

from . import offer_deck
from .crm_document import _group
from .offer_review import Draft
from .offer_preview import check_widths, covers
from .project_table import _bundle, inspect_table


@dataclass(frozen=True)
class Brief:
    table: str
    quote: str
    headers: tuple[str, ...]
    email: str
    amount: str
    max_total: int  # integer kopecks, including preparation
    max_hours: int
    min_revisions: int
    revision: int
    sheet: str | None = None
    covers: tuple[int, ...] = ()


def _inputs(store, actor, project, brief):
    if (type(brief) is not Brief or type(brief.headers) is not tuple
            or not 2 <= len(brief.headers) <= 32
            or any(type(s) is not str or not 1 <= len(s) <= 256
                   for s in (brief.table, brief.quote, brief.email, brief.amount, *brief.headers))
            or not brief.quote.endswith(".json")
            or not brief.table.endswith((".csv", ".xlsx"))
            or (brief.sheet is not None and (type(brief.sheet) is not str
                or not 1 <= len(brief.sheet) <= 31 or not brief.table.endswith(".xlsx")))
            or any(type(v) is not int or not lo <= v <= hi for v, lo, hi in (
                (brief.revision, 1, 9999), (brief.min_revisions, 0, 9),
                (brief.max_total, 1, 10**12), (brief.max_hours, 1, 720)))):
        raise ValueError("Invalid sample scope")
    if type(brief.covers) is not tuple or brief.covers:
        check_widths(brief.covers)
    table = store.read(actor, project, brief.table)
    quote = store.read(actor, project, brief.quote)
    if not 1 <= len(quote) <= 4096:
        raise ValueError("Invalid quote length")
    binding = ["crm-sample-v1", project, actor, asdict(brief),
               sha256(table).hexdigest(), sha256(quote).hexdigest()]
    encoded = json.dumps(binding, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return table, quote, sha256(encoded).hexdigest()


def snapshot(store, actor, project, brief):
    """Record once when selecting inputs. Reuse this pin when retrying the job."""
    return _inputs(store, actor, project, brief)[2]


def _distinct(pairs):
    result = dict(pairs)
    if len(pairs) != len(result):
        raise ValueError("Duplicate term")
    return result


def _terms(raw, brief, report):
    try:
        terms = json.loads(raw.decode("utf-8"), object_pairs_hook=_distinct)
    except (ValueError, RecursionError):
        raise ValueError("Malformed quote") from None
    limits = dict(base=(0, 99999999), rate=(1, 999999), hours=(1, brief.max_hours),
                  revisions=(brief.min_revisions, 9), total=(1, brief.max_total),
                  revision=(brief.revision, brief.revision), records=(1, 500))
    if (type(terms) is not dict or terms.keys() != limits.keys() | {"currency"}
            or terms["currency"] != "RUB"
            or any(type(terms[k]) is not int or not lo <= terms[k] <= hi
                   for k, (lo, hi) in limits.items())):
        raise ValueError("Quote outside agreed scope")
    records, clean, flags = _group(report)
    if terms["records"] != records or terms["total"] != terms["base"] + records * terms["rate"]:
        raise ValueError("Quote does not match table or price")
    return dict(records=records, flagged=records - clean,
                repeats=len(flags["email_repeated"]),
                contacts=len(flags["email_missing"]) + len(flags["email_format"]),
                amounts=len(flags["amount_missing"]) + len(flags["amount_invalid"]),
                **{k: terms[k] for k in ("base", "rate", "hours", "revisions", "revision")})


def prepare(store, actor, project, brief, pin, *, cancelled=lambda: False):
    """Produce a checked archive atomically. There is no recipient or send action."""
    def check():
        if cancelled() is not False:
            raise CancelledError()

    check()
    table, quote, digest = _inputs(store, actor, project, brief)
    if type(pin) is not str or pin != digest:
        raise ValueError("Sample inputs changed")
    _, report = inspect_table(table, brief.table, brief.sheet, brief.headers,
                              brief.email, brief.amount)
    terms = _terms(quote, brief, report)
    check()
    offer = offer_deck.export_offer(**terms)
    check()
    extras = {"offer.pdf": offer}
    if brief.covers:
        extras.update(covers(offer, terms, brief.covers))
    else:
        offer_deck.verify_offer(offer, **terms)
    check()
    bundle = _bundle(report, brief.revision, extras=extras)
    check()
    if snapshot(store, actor, project, brief) != pin:
        raise ValueError("Sample inputs changed during rendering")
    target = f"sample-{pin}.zip"
    created = store.create(actor, project, target, bundle, cancelled=cancelled)
    if store.read(actor, project, target) != bundle:
        raise ValueError("Unverified sample archive")
    total = terms["base"] + terms["records"] * terms["rate"]
    message = (f"Проверил пример перед импортом в CRM. Всего записей — {terms['records']}, "
               f"с замечаниями — {terms['flagged']}. В отчёте есть номера строк и рекомендации. "
               f"Проверка такой таблицы стоит {total // 100},{total % 100:02d} ₽. "
               f"Срок от получения файла — {terms['hours']} ч. "
               f"Включено правок — {terms['revisions']}.")
    if terms["repeats"]:
        message += " Как отличить повторные сделки от дублей при совпадении почты?"
    return dict(created=created, output=target, records=terms["records"],
                flagged=terms["flagged"], total=total,
                hours=terms["hours"], revisions=terms["revisions"],
                draft=Draft(message, pin, sha256(bundle).hexdigest()))
