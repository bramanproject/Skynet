"""Static view of one already authorized demo order. No routing or data access."""
from html import escape


_STATES = {
    "working": "В работе", "review": "На проверке",
    "revision": "На доработке", "accepted": "Результат принят",
}
_LABELS = {
    "client": "Вы", "team": "Команда", "delivery": "Передан результат",
    "revise": "Запрошена доработка", "accept": "Приёмка подтверждена",
}

_HEAD = """<!doctype html>
<html lang="ru"><head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Проверка таблицы CRM · Skynet</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#f4f7f6;color:#103c40;font:16px/1.5 system-ui,sans-serif}
main{width:min(100% - 40px,940px);margin:0 auto;padding:28px 0 60px}
header,li div{display:flex;align-items:center;justify-content:space-between;gap:12px}
header{border-bottom:1px solid #cdddda;padding-bottom:20px}
header b{letter-spacing:.16em;font-size:16px}
header span{color:#28665e;background:#deeee9;padding:5px 12px;border-radius:20px;font-size:13px}
h1{font-size:clamp(28px,5vw,42px);line-height:1.13;letter-spacing:-.035em;margin:32px 0 26px}
article{display:grid;grid-template-columns:1fr 1.8fr;align-items:start;gap:24px}
aside,section{padding:26px;border-radius:18px;min-width:0}
aside{background:#103c40;color:white}
aside small{color:#b0d9d3;font-size:14px}
aside strong{display:block;font-size:23px;line-height:1.25;color:#95eed0;margin-top:4px}
dl{display:grid;grid-template-columns:1fr 1fr;gap:16px 10px;border-top:1px solid #416568;
margin:20px 0 0;padding-top:18px}
dl div:first-child{grid-column:1/-1}
dt{font-size:14px;color:#cae0de}dd{overflow-wrap:anywhere;margin:2px 0 0;font-weight:600;font-variant-numeric:tabular-nums}
section{background:white;border:1px solid #d9e4e1}
h2{font-size:21px;margin:0 0 18px}
ol{margin:0;padding:0;list-style:none}
li{position:relative;padding:0 0 22px 22px}
li:last-child{padding-bottom:0}
li:before,li:after{content:"";position:absolute;left:0;top:8px}
li:before{border-radius:50%;width:9px;height:9px;background:#158375}
li:not(:last-child):after{left:4px;top:19px;border-left:1px solid #ccded8;bottom:-4px}
li div{flex-wrap:wrap;gap:4px 12px}
li span,section>p{font-size:14px;color:#516b6c}
li p{margin:4px 0 0;color:#334f50;overflow-wrap:anywhere;white-space:pre-wrap}
@media(max-width:740px){
main{width:calc(100% - 28px);padding-top:18px}article{grid-template-columns:100%;gap:14px}
aside,section{padding:18px}h1{margin:22px 0 18px}dl{margin-top:14px;padding-top:14px;gap:10px}
}
@media print{body,aside{background:white}aside,aside small,aside strong,dt{color:#103c40}
li,aside{break-inside:avoid}article{display:block}main{width:100%;padding:0}}
</style></head><body><main>
<header><b>SKYNET</b><span>Демонстрация</span></header>
<h1>Проверка таблицы CRM</h1>"""


def _number(value, low, high):
    return type(value) is int and low <= value <= high


def _event(row):
    if (type(row) is not dict or row.keys() != {"kind", "version", "text"}
            or type(row["kind"]) is not str or row["kind"] not in _LABELS
            or not _number(row["version"], 0, 10) or type(row["text"]) is not str
            or (row["kind"] in {"delivery", "accept"} and row["text"])):
        raise ValueError("Invalid client event")
    message = row["text"]
    message.encode("utf-8", errors="strict")
    detail = f'<p dir="auto">{escape(message)}</p>' if message else ""
    version = f'<span>Версия {row["version"]}</span>' if row["version"] else ""
    return f'<li><div><b>{_LABELS[row["kind"]]}</b>{version}</div>{detail}</li>'


def render(view: dict) -> str:
    """Render the permitted projection only. The controller checks access first."""
    if (type(view) is not dict or view.keys() != {"state", "price", "version", "remaining", "history"}
            or type(view["state"]) is not str or view["state"] not in _STATES
            or not _number(view["price"], 1, 2**63 - 1)
            or not _number(view["version"], 0, 10) or not _number(view["remaining"], 0, 9)
            or type(view["history"]) is not tuple):
        raise ValueError("Invalid client view")
    rubles, kopecks = divmod(view["price"], 100)
    price = f"{rubles:,}".replace(",", " ") + f",{kopecks:02d} ₽"
    version = view["version"] or "Ещё нет"
    history = view["history"]
    notice = f"<p>Последние 200 из {len(history)}</p>" if len(history) > 200 else ""
    items = "".join(_event(row) for row in history[-200:])
    timeline = f"<ol>{items}</ol>" if items else "<p>Событий пока нет</p>"
    return _HEAD + f"""
<article><aside><small>Статус заказа</small><strong>{_STATES[view["state"]]}</strong>
<dl><div><dt>Стоимость</dt><dd>{price}</dd></div>
<div><dt>Версия</dt><dd>{version}</dd></div>
<div><dt>Осталось правок</dt><dd>{view["remaining"]}</dd></div></dl></aside>
<section><h2>История заказа</h2>{notice}{timeline}</section></article>
</main></body></html>"""
