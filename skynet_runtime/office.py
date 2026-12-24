"""Portable, inert owner snapshot. No cookies, raw conversations, external assets or scripts."""
from datetime import datetime, timedelta, timezone
from html import escape
from . import audit, mission, owner_plan, processes

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#081521;color:#edf6ff;font:16px/1.52 system-ui,sans-serif}
main{max-width:950px;margin:auto;padding:36px 5% 80px}header,small{color:#70e1c0;font-weight:600}
header{letter-spacing:.14em}h1{font-size:clamp(28px,5vw,46px);margin:18px 0 0;letter-spacing:-.04em}
p,li{color:#c3d3de}b,a{color:#8eddec}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(138px,1fr));gap:10px}
article,details,aside{background:#102436;border:1px solid #264259;border-radius:14px;padding:16px;margin:9px 0}
article b{display:block;font-size:30px;color:white}aside{border-left:4px solid #70e1c0}summary{cursor:pointer;font-weight:600}
h2{font-size:21px;margin:32px 0 14px}li{margin:7px 0}td{padding:9px 0;border-bottom:1px solid #264259}
td:last-child{padding-left:12px;color:#8eddec;text-align:right}table{width:100%;border-collapse:collapse}
"""
LABELS = dict(done="Готово", new="В очереди", held="Ожидает", running="В работе",
              blocked="Блокировка", retry="Повтор", failed="Ошибка", deferred="Отложено")


def render(data, plan):
    stamp = datetime.fromisoformat(data["at"]).astimezone(timezone(timedelta(hours=3)))
    cycle = data.get("cycle", {})
    steps = cycle.get("steps", [])
    completed = sum(x["state"] == "done" for x in steps)
    state = "Пауза" if data["paused"] else "Очередь включена"
    html = ['''<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Skynet · Пульт результатов</title><style>''', STYLE, '</style></head><body><main>',
            f'<header>SKYNET &nbsp; / &nbsp; {stamp:%d.%m.%Y %H:%M} МСК</header>',
            f'<h1>{state}</h1><p>Снимок сервера · {escape(data["sha"] or "версия неизвестна")}. '
            'Для обновления отправь /office в личном боте. Файл доступен всем, у кого есть его копия.</p><section>']
    for label, value in [("Исполнители",f'{data["workers"]}/{data["capacity"]}'),
                         ("Активные операции",len(data["active"])),("Задания в очереди",data["queued"]),
                         ("Локальные этапы",f"{completed}/{len(steps)}" if steps else "—")]:
        html.append(f"<article>{label}<b>{escape(str(value))}</b></article>")
    html.append('</section><p>Локальные этапы относятся к этой версии сервера. Программа развития содержит 100 отдельных пунктов.</p>')
    try:
        criteria = audit.stage_checks()
    except (OSError, ValueError, KeyError, TypeError):
        criteria = {}
        html.append("<p>Нужна сверка критериев ЭТАПА 2. Предложение приостановлено.</p>")
    brief = cycle.get("brief") if criteria else None
    if brief and data["development"] and not data["paused"] and not getattr(plan,"cached",False):
        html.append(f'<aside><small>ПРЕДЛОЖЕНИЕ ДИРЕКТОРА · №{int(brief["number"])}</small>'
                    f'<h2>{escape(brief["goal"])}</h2><p>{escape(brief["check"])}</p></aside>')
    work = cycle.get("work")
    if work and data["development"] and not data["paused"] and not getattr(plan,"cached",False):
        html.append('<h2>Работа по аудиту</h2><p>'+escape(processes.work_summary(work))+'</p><table>')
        for action in work["actions"]:
            html.append(f'<tr><td>{escape(action["label"])}</td><td>{LABELS[action["status"]]}</td></tr>')
        html.append('</table>')
        for gap in work.get("gaps",[]):
            html.append("<details><summary>Недостающий навык · "+escape(gap["goal"])+"</summary>")
            for field in ("inputs","output","acceptance","rollback"):
                html.append("<p>"+escape(gap[field])+"</p>")
            html.append("</details>")
    html.append("<h2>Где остановились</h2>")
    summary=audit.audit_resume.summary(audit.PLAN,audit.RECORDS,audit.TRACKS,audit.CHANGED)
    html.extend("<p>"+escape(line)+"</p>" for line in summary.splitlines())
    html.append('<h2>Поручения</h2>')
    if getattr(plan,"cached",False):
        html.append('<p>Доступна только сохранённая копия плана.</p>')
    if not plan:
        html.append('<p>План недоступен.</p>')
    html.append('<table>')
    for row in owner_plan.ordered(plan,active=False):
        title = mission.TOPICS.get(row["id"]) if row["source"] == "chat" else None
        html.append(f'<tr><td>{escape(title or "Личное поручение")}</td><td>{owner_plan.STATE[row["status"]]}</td></tr>')
    html.append('</table><h2>Выполнение на сервере</h2>')
    for item in steps:
        html.append(f'<details><summary>{escape(item["label"])}</summary>'
                    f'{LABELS.get(item["state"],"Нет данных")} · Проверок {int(item.get("checks") or 0)}</details>')
    if not steps:
        html.append('<p>Нет данных об этапах. Повтори запрос после синхронизации.</p>')
    html.append('<h2>ЭТАП 2 · Руководство · 10 этапов</h2>')
    for i, stage in enumerate(audit.PLAN["stages"]):
        html.append(f'<details><summary>{i+1}. {escape(stage["name"])}</summary><ol start="{10*i+1}">')
        for n,text in enumerate(stage["steps"],10*i+1):
            record=audit.RECORDS.get(n,{"state":"stale"})
            label=audit.audit_resume.LABEL[record["state"]]
            html.append(f'<li>{escape(text)} · <b>{label}</b>')
            if record.get("scope") and record['state']!='stale':
                html.append('<br>'+escape(record["scope"])+'<br>Дальше · '+escape(record["next"]))
            if n in criteria:
                html.append("<br>Проверка · "+escape(criteria[n]))
            html.append('</li>')
        html.append(f'</ol><small>{escape(stage["outcome"])}</small></details>')
    html.append('<p>Личный бот · /processes для быстрой проверки · /plan для плана</p></main></body></html>')
    return "".join(html).encode("utf-8")


def snapshot(store, settings):
    return render(processes.snapshot(store,settings),owner_plan.current())
