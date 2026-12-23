"""Private, bounded invoice review. No storage, account access, inference or payments."""
import csv
from collections import defaultdict
import hashlib
import json
import re
from pilots.invoice_review import LABELS, demo, reconcile, extract
from .director_core import CONTACT, SECRET

HEADER = "sku;unit;qty;price;amount"
RU = "код;ед;количество;цена;сумма"
HELP = ("Пришли одним сообщением до 50 обезличенных строк. Пример\n"
        "/invoice 350\nкод;ед;количество;цена;сумма\nA1;шт;3;120;350\n"
        "После команды укажи итог. Одна валюта, цены с налогами. "
        "Используй условные коды без имён, реквизитов и секретов. /invoice demo")
STATUS = {"matches":"сходится", "mismatch":"не сходится", "unknown":"не проверен"}


def review(raw, declared):
    result = reconcile(raw,declared,{})
    # Without a supplied price list, warn once instead of marking every line as anomalous.
    findings = []
    for row in result["review"]:
        flags = [code for code in row["flags"] if code!="unknown"]
        if flags:
            findings.append({"line":row["line"],"flags":flags})
    return dict(records=result["records"],total_status=result["total_status"],review=findings)


def process(body):
    body = body.strip()
    if body.casefold() in ("","demo"):
        return demo()
    if len(body)>4000 or SECRET.search(body) or CONTACT.search(body) or "\x00" in body:
        return HELP
    lines = body.splitlines()
    if not 3<=len(lines)<=52 or lines[1].strip().casefold() not in (HEADER,RU):
        return HELP
    try:
        raw = ("\n".join([HEADER,*lines[2:]])).encode()
        entries = extract(raw)
        if len(entries)!=len(lines)-2 or any(
                not re.fullmatch(r"[a-zA-Zа-яА-ЯёЁ0-9_-]{1,24}",row["sku"].strip())
                or not re.fullmatch(r"[a-zA-Zа-яА-ЯёЁ0-9²³.]{1,10}",row["unit"].strip())
                for row in entries):
            return HELP
        result = review(raw,lines[0].strip())
    except (ValueError,csv.Error):
        return HELP
    groups = defaultdict(list)
    for row in result["review"]:
        for code in row["flags"]:
            groups[code].append(str(row["line"]))
    out = ["Сверка счёта · без заголовка, с 1",
           f"Строк {result['records']}, на проверку {len(result['review'])}.",
           "Итог по указанным суммам "+STATUS[result["total_status"]]+"."]
    for code,indices in groups.items():
        out.append(LABELS[code].capitalize()+" — "+", ".join(indices)+".")
    out.append("Цены с прайсом не сравнивались. Повторы не удалены. Оплата не выполнялась.")
    return "\n".join(out)


def receipt(raw,declared):
    """Stable key and data-minimised result for one synthetic desk task."""
    if not isinstance(raw,bytes) or len(raw)>65536:
        raise ValueError("Invalid input")
    content = json.dumps(review(raw,declared),sort_keys=True,separators=(",",":"))
    return hashlib.sha256(declared.encode()+b"\x00"+raw).hexdigest(),content


def run_queue(pending, download, save, readback, *, journal=None):
    """Adapters expose only records in a fixed offline desk. Ambiguous writes never retry."""
    counts = dict(checked=0,invalid=0,existing=0,failed=0)
    if not isinstance(pending,list) or len(pending)>10:
        raise ValueError("Unexpected queue")
    seen = set()
    for key in pending:
        if not isinstance(key,str) or not re.fullmatch("case[0-9]{1,2}",key) or key in seen:
            raise ValueError("Bad task")
        seen.add(key)
    for key in pending:
        try:
            raw,declared = download(key)
            try:
                signature,content = receipt(raw,declared)
            except (ValueError,csv.Error):
                counts["invalid"] += 1
                continue
            expected = signature+" "+content
            previous = readback(key)
            if journal is not None:
                decision = journal.decide(key,expected,previous)
                if decision!="write":
                    counts["existing" if decision=="existing" else "failed"] += 1
                    continue
            elif previous:
                counts["existing" if previous==expected else "failed"] += 1
                continue
            try:
                save(key,expected)
            except (TimeoutError,RuntimeError):
                # The click may have committed even if the driver timed out.
                pass
            observed = readback(key)
            verified = observed==expected
            if verified and journal is not None:
                verified = journal.decide(key,expected,observed)=="existing"
            counts["checked" if verified else "failed"] += 1
        except (OSError,RuntimeError,ValueError):
            counts["failed"] += 1
    return counts


def exercise(seed):
    n = 2+seed%41
    raw = (HEADER+f"\nA;kg;{n};2;{2*n+1}").encode()
    records = {"case1":(raw,str(2*n)),"case2":(b"damaged","0"),
               "case3":((HEADER+"\nB;kg;0,125;10,2;1,28").encode(),"1.28")}
    saved = {}
    def run():
        return run_queue(list(records),records.__getitem__,saved.__setitem__,lambda k:saved.get(k,""))
    first = run()
    second = run()
    return (first==dict(checked=2,invalid=1,failed=0,existing=0)
            and second==dict(checked=0,invalid=1,failed=0,existing=2)
            and json.loads(saved["case1"].split(" ",1)[1])==
                dict(records=1,total_status="mismatch",review=[dict(line=1,flags=["math"])])
            and json.loads(saved["case3"].split(" ",1)[1])==
                dict(records=1,total_status="matches",review=[]))
