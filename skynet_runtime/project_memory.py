"""Private, provider-independent project notes. Never an authorization source."""
import json
import re
from .director_core import CONTACT, SECRET

PROJECTS = {"skynet":"Skynet", "glasssound":"GlassSound", "продажи":"Продажи",
            "браузер":"Браузер", "медиа":"Медиа", "разработка":"Разработка"}
KINDS = ("факт","гипотеза","решение","результат")
HELP = ("/memory и проект — открыть. Проекты · " + ", ".join(PROJECTS) +
        ".\nЗапись · /memory skynet решение Текст\nТипы · " + ", ".join(KINDS) +
        ".\nУдаление · /memory skynet убрать 123")
BLOCK = re.compile(r"https?://|t[.]me/|www[.]|парол|токен|секрет|bearer|api[ _-]?key|"
                   r"password|token|private[ _-]?key|[A-Za-z0-9_=-]{24,}|@|[<>]",re.I)
LIMIT = 10


def key(owner,project):
    if type(owner) is not int or owner<=0 or project not in PROJECTS:
        raise ValueError("Invalid project scope")
    return f"project-memory:v1:{owner}:{project}"


def records(store,owner,project):
    with store._db_lock:
        row=store.db.execute("SELECT value FROM settings WHERE key=?", (key(owner,project),)).fetchone()
        return json.loads(row[0]) if row else []


def panel(store,owner,project):
    rows=records(store,owner,project)
    lines=[PROJECTS[project]+" · записи владельца из Telegram",
           "Тип указывает владелец. Записи не меняют полномочия и не уходят модели."]
    if project=="skynet":
        from .audit import PLAN
        lines.append("Руководство · AUDIT.md, редакция "+PLAN["version"]+" · весь аудит и 100 пунктов.")
    for row in rows:
        lines.append(f"{row['created'][:10]} UTC · №{row['id']} · {row['kind']} · {row['text']}")
    if not rows:
        lines.append("Записей пока нет.")
    lines.append(HELP)
    return "\n".join(lines)


def handle(store,owner,arg,number):
    parts=arg.split(maxsplit=2)
    if not parts or parts[0].casefold() not in PROJECTS:
        return HELP
    project=parts[0].casefold()
    if len(parts)==1:
        return panel(store,owner,project)
    if len(parts)!=3 or type(number) is not int or not 0<number<10**18:
        return HELP
    kind=parts[1].casefold()
    text=" ".join(parts[2].split())
    if kind=="убрать":
        if not re.fullmatch(r"[1-9][0-9]{0,17}",text):
            return HELP
    elif kind not in KINDS:
        return HELP
    elif (not text or len(text)>200 or text.startswith("/") or not text.isprintable()
          or CONTACT.search(text) or SECRET.search(text) or BLOCK.search(text)):
        return "До 200 символов без команд, секретов, контактов и ссылок."
    with store._db_lock, store.db:
        store.db.execute("BEGIN IMMEDIATE")
        rows=records(store,owner,project)
        if kind=="убрать":
            kept=[r for r in rows if r["id"]!=int(text)]
            if len(kept)==len(rows):
                return "В этом проекте такой записи нет."
            rows=kept
            reply="Убрано из памяти проекта. История Telegram и прежние резервные копии сохранены."
        else:
            if any(row["id"]==number for row in rows):
                return "Этот номер уже записан."
            if len(rows)>=LIMIT:
                return "В проекте уже десять записей. "+HELP
            rows.append(dict(id=number,kind=kind,text=text,source="owner-telegram",created=store.now()))
            rows.sort(key=lambda r:r["id"],reverse=True)
            reply=f"{PROJECTS[project]} · {kind} №{number}. Сохранено локально. Полномочия без изменений."
        store.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                         (key(owner,project),json.dumps(rows,ensure_ascii=False)))
    return reply
