"""One private offline batch. Only generated placeholders reach the bundled browser page."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import time

from .browser_desk import _session
from .crm_audit import audit, MAX_BYTES
from .crm_product import render

ISSUES = {"email_format":"Формат почты", "email_missing":"Нет почты",
          "amount_invalid":"Неверная сумма", "amount_missing":"Нет суммы",
          "email_repeated":"Повтор почты"}


def prepare(raw):
    checks = audit(raw).splitlines()[1:]
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""),
                           delimiter=";", strict=True))[1:]
    groups = {}
    for i, (email, _) in enumerate(rows, 1):
        groups.setdefault(email.strip().casefold(), []).append(i)
    masked = ["email;amount"]
    expected = ["Строка;Проверка;Действие"]
    for i, (line, row) in enumerate(zip(checks, rows, strict=True), 1):
        flags = line.split(";")[1].split("|") if not line.endswith(";ok") else []
        group = groups[row[0].strip().casefold()]
        email = f"row{group[0]}@example.test"
        if "email_missing" in flags:
            email = ""
        elif "email_format" in flags:
            email = "invalid"
        amount = "" if "amount_missing" in flags else "0" if "amount_invalid" in flags else "1"
        masked.append(email+";"+amount)
        actions = []
        for flag in flags:
            if flag == "email_repeated":
                peer = group[1] if group[0] == i else group[0]
                actions.append(f"Сверить с № {peer}")
            else:
                actions.append("Сверить адрес" if flag.startswith("email") else "Сверить сумму")
        labels = " | ".join(ISSUES[f] for f in flags) or "Без замечаний"
        expected.append(f"{i};{labels};{' | '.join(actions)}")
    return "\n".join(masked).encode(), "\r\n".join(expected).encode("utf-8-sig")


def browser_report(call, element, folder, data):
    page = folder/"audit.html"
    page.write_text(render(), encoding="utf-8")
    source = folder/"input.csv"
    source.write_bytes(data)
    call("POST","/url",{"url":page.as_uri()})
    call("POST",element("#reset")+"/click",{})
    call("POST",element("#file")+"/value",{"text":str(source)})
    for _ in range(100):
        if call("GET",element("#source")+"/text") == "Файл · локальный отчёт":
            break
        time.sleep(.05)
    else:
        raise RuntimeError("Upload not confirmed")
    call("POST",element("#download")+"/click",{})
    target = folder/"Linevia-audit.csv"
    for _ in range(100):
        if target.is_file():
            return bounded_read(target)
        time.sleep(.05)
    raise RuntimeError("Download not confirmed")


def bounded_read(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("Regular file required")
        return stream.read(MAX_BYTES+1)


def process(raw, out):
    masked, expected = prepare(raw)
    key = hashlib.sha256(b"linevia-v1\0"+raw).hexdigest()
    target = out/(key+".csv")
    if target.exists():
        return "reused" if bounded_read(target) == expected else "conflict"
    report = _session("crm-batch", batch_data=masked)
    if report != expected:
        return "mismatch"
    # Publish a complete verified file without clobbering a concurrent winner.
    with tempfile.NamedTemporaryFile(dir=out) as tmp:
        tmp.write(report)
        tmp.flush()
        os.fsync(tmp.fileno())
        try:
            os.link(tmp.name, target)
        except FileExistsError:
            return "reused" if bounded_read(target) == expected else "conflict"
    return "verified"


def run(root):
    inbox, out = root/"inbox", root/"reports"
    if inbox.is_symlink() or out.is_symlink() or not inbox.is_dir():
        raise ValueError("Expected private inbox")
    out.mkdir(exist_ok=True, mode=0o700)
    results = {}
    for source in sorted(inbox.glob("*.csv")):
        try:
            status = process(bounded_read(source), out)
        except (ValueError, csv.Error):
            status = "invalid"
        except (OSError, RuntimeError):
            status = "unavailable"
        results[status] = results.get(status,0)+1
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    counts = run(parser.parse_args().root)
    print(json.dumps(counts,sort_keys=True))
    raise SystemExit(int(bool(counts.keys()-{"verified","reused"})))
