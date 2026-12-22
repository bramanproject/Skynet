"""Audit 34. Offline HTML slides from one anonymized CRM export.

python -m pilots.crm_slides < sample.csv > review.html
Print to PDF in landscape, with browser headers and footers disabled.
"""
from collections import Counter
import csv
import sys

from .crm_audit import audit, MAX_BYTES


LABELS = {
    "email_missing": "Нет адреса",
    "email_format": "Ошибка в формате адреса",
    "email_repeated": "Адрес повторяется",
    "amount_missing": "Нет суммы",
    "amount_invalid": "Ошибка в сумме",
}

STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#d9e3eb;font:2vw/1.26 Arial,sans-serif;color:#142d44}
section{padding:4vw 6vw;background:#fafbf8;margin:0 auto 2vw;min-height:56.25vw;
display:flex;flex-direction:column;justify-content:space-between}
section:first-child{background:#102b41;color:#fff}
header{display:flex;justify-content:space-between;font-size:1.55vw;letter-spacing:.1em}
h1,h2,p{margin:0}
h1,h2{font-size:4vw;line-height:1.1;letter-spacing:-.03em}
strong{font-size:10vw;color:#80ebc7;letter-spacing:-.06em}
.row{display:grid;grid-template-columns:31% 1fr 8%;align-items:center;margin:1.4vw 0}
.track{background:#e2ebe9;height:1.15vw}
.bar{display:block;height:100%;background:#087868}
b{text-align:right;font-variant-numeric:tabular-nums}
article{border-top:1px solid #82999b;padding:1.35vw 0}
footer{font-size:1.6vw}
@media screen and (max-width:640px){
body{font-size:17px}section{min-height:90svh;padding:8vw 6vw;gap:24px}
header,footer{font-size:14px}h1,h2{font-size:30px}strong{font-size:60px}
.row{grid-template-columns:1fr auto;gap:7px;margin:17px 0}
.track{grid-area:2/1/3/3;height:7px}article{padding:16px 0}
}
@page{size:320mm 180mm;margin:0}
@media print{
body{print-color-adjust:exact;-webkit-print-color-adjust:exact}
section{height:179mm;min-height:0;margin:0;break-inside:avoid}
section+section{break-before:page}
}
"""


def slides(raw):
    """Only computed numbers and fixed labels may enter the presentation."""
    rows = audit(raw).splitlines()[1:]
    total = len(rows)
    counts = Counter()
    flagged = 0
    for line in rows:
        _, flags = line.split(";")
        if flags == "ok":
            continue
        codes = flags.split("|")
        if not set(codes).issubset(LABELS):
            raise ValueError("Unknown check")
        counts.update(codes)
        flagged += 1

    chart = "".join(
        f'<div class="row"><span>{title}</span><div class="track">'
        f'<span class="bar" style="width:{counts[code]*100/total:.2f}%"></span></div>'
        f'<b>{counts[code]}</b></div>'
        for code, title in LABELS.items()
    )
    actions = []
    if counts["email_missing"] or counts["email_format"]:
        actions.append("Сверить пустые и некорректные адреса с источником.")
    if counts["email_repeated"]:
        actions.append("Проверить повторяющиеся адреса. У одного клиента может быть несколько заказов.")
    if counts["amount_invalid"] or counts["amount_missing"]:
        actions.append("Сверить суммы с первичными документами. Не подставлять ноль вместо пропуска.")
    if flagged:
        actions.append("После исправлений повторить проверку и сравнить обе выгрузки по ID.")
    else:
        actions.append("Сверить полноту выгрузки по ID и контрольным суммам.")
        actions.append("Выборочно проверить адреса и суммы по первичным документам.")
    steps = "".join(f"<article>{action}</article>" for action in actions)
    return f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Проверка выгрузки CRM</title><style>{STYLE}</style></head>
<body>
<section><header>CRM / ПРОВЕРКА ДАННЫХ <span>01 / 03</span></header>
<h1>Сколько строк требуют проверки</h1>
<p><strong>{flagged} из {total}</strong></p>
<p>Без замечаний по формату и повторам — {total-flagged}</p>
<footer>Каждая строка учтена один раз, даже если в ней несколько ошибок.</footer></section>
<section><header>CRM / ДИАГНОСТИКА <span>02 / 03</span></header>
<h2>Строки по типам замечаний</h2>
<div>{chart}</div>
<footer>Полная шкала — {total}. Одна строка может попасть в несколько категорий.</footer></section>
<section><header>CRM / СЛЕДУЮЩИЕ ШАГИ <span>03 / 03</span></header>
<h2>Что проверить перед импортом</h2>
<div>{steps}</div>
<footer>Проверка формата не подтверждает достоверность данных. Импорт не выполнялся.</footer></section>
</body></html>"""


if __name__ == "__main__":
    try:
        page = slides(sys.stdin.buffer.read(MAX_BYTES + 1))
    except (ValueError, csv.Error):
        raise SystemExit("Expected anonymized email;amount CSV in UTF-8") from None
    sys.stdout.buffer.write(page.encode("utf-8"))
