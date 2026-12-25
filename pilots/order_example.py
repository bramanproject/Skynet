"""Disposable two-edition CRM order. Write only the fictional client's HTML to stdout."""
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from .offer_delivery import Brief, snapshot
from .order_desk import OrderDesk
from .order_settlement import Ledger
from .project_files import ProjectFiles


def _revision(store, desk, client, edition):
    """The second input corrects amounts while retaining two legitimate deals."""
    rows = ["Код;Итого;Адрес"]
    for i in range(1, 13):
        address = 3 if i == 8 else i
        amount = {5: "-1", 10: ""}.get(i, "18,50") if edition == 1 else "18,50"
        rows.append(f"{i:03};{amount};demo{address}@example.test")
    terms = dict(currency="RUB", records=12, base=90000, rate=2500, total=120000,
                 hours=24, revisions=1, revision=edition)
    brief = Brief(f"rows-{edition}.csv", f"quote-{edition}.json", ("Адрес", "Код", "Итого"),
                  "Адрес", "Итого", 120000, 24, 1, edition)
    actor = ("worker", "studio")
    store.create(*actor, brief.table, "\n".join(rows).encode())
    store.create(*actor, brief.quote, json.dumps(terms).encode())
    pin = snapshot(store, *actor, brief)
    delivery = desk.deliver("a"*64, store, actor[0], brief, pin)
    data = client.receive(edition)
    digest = sha256(data).hexdigest()
    if delivery != dict(created=True, version=edition, digest=digest):
        raise ValueError("Missing handoff")
    with ZipFile(BytesIO(data)) as archive:
        expected = ["3;email_repeated", "8;email_repeated"]
        if edition == 1:
            expected.insert(1, "5;amount_invalid")
            expected.append("10;amount_missing")
        rows = archive.read("checks.csv").decode().splitlines()[1:]
        if len(rows) != 12 or [s for s in rows if not s.endswith(";ok")] != expected:
            raise ValueError("Unexpected table review")
    return digest, data


def example():
    """Return the client projection, the final bundle and separate controller totals."""
    with TemporaryDirectory() as tmp, closing(sqlite3.connect(":memory:")) as accounts:
        root = Path(tmp).resolve()
        (root / "studio").mkdir(mode=0o700)
        path = root / "orders.sqlite"
        store = ProjectFiles(root, {("worker", "studio"): {"read", "create"}})
        case, principal = "a"*64, "b"*64
        with closing(sqlite3.connect(path)) as db:
            desk = OrderDesk(db)
            desk.open(case, "studio", principal, price=120000, revisions=1, hours=24)
            client = desk.client(principal, case)
            client.comment("brief", "Проверьте 12 записей перед импортом. Если адреса совпадают, сохраните обе сделки.")
            desk.reply(case, "start", "Проверим формат адресов, повторы и суммы. Исходная таблица останется без изменений.")
            first, _ = _revision(store, desk, client, 1)
            desk.reply(case, "result", "В строках 3 и 8 совпадает почта. В строке 5 сумма отрицательная, в строке 10 она пропущена.")
            client.revise("fix", 1, first, "Это разные сделки. Я поправил обе суммы, проверьте новую таблицу.")
        with closing(sqlite3.connect(path)) as db:
            desk = OrderDesk(db)
            client = desk.client(principal, case)
            final, data = _revision(store, desk, client, 2)
            desk.reply(case, "rechecked", "Обе суммы теперь проходят проверку. В отчёте остались только отметки о совпадении адресов. Все 12 записей сохранены.")
            client.accept("done", 2, final)
            page = client.page()
            ledger = Ledger(accounts)
            ledger.register(case, desk.accepted_price(case), accepted=True)
        # These simulated confirmations are independent of the client conversation.
        for event, kind, amount, receipt in (
                ("1", "payment", 120000, "f"*64), ("2", "payment", 120000, "f"*64),
                ("3", "refund", 10000, "f"*64), ("4", "fee", 3500, "f"*64),
                ("5", "cost", 40000, None)):
            ledger.record(case, event*64, kind, amount, confirmed=True, payment=receipt)
        return page, data, ledger.summary(case)


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit("This example takes no arguments")
    sys.stdout.buffer.write(example()[0].encode())
