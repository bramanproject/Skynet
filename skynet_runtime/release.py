"""Private release of a single reproducible product, never arbitrary model content."""
import base64
from contextlib import closing
from datetime import datetime, timezone
import sqlite3
import hashlib
import http.client
import json
import os
import re
import secrets
import time
from pathlib import Path

from .director_core import _BRANCH, _REPO, installed_revision
from .workshop import product

TARGET = "deliver/Linevia-CRM.html"
MUTATION = """mutation Save($input:CreateCommitOnBranchInput!) {
 createCommitOnBranch(input:$input){commit{oid}} }"""


def access():
    return ("GitHub · подготовка коммита Linevia доступна. Права проверяются при отправке."
            if os.getenv("SKYNET_GITHUB_TOKEN") else
            "GitHub · могу подготовить Linevia. Права записи нет. Доступ этого чата не передаётся боту.")


def runtime(store):
    from .director_core import installed_modules
    return ("Railway · "+(installed_revision()[:12] or "версия не определена")
            +f" · модулей {len(installed_modules())}. "
            +("Очередь на паузе." if store.is_paused() else "Очередь включена.")
            +" Управление инфраструктурой через API не подключено.\n"+access())


def verify_backup(store):
    from .backup import _readonly, verify_database
    day = datetime.now(timezone.utc).date().isoformat()
    root = store.path.parent/"backups"
    path = root/f"skynet-{day}.sqlite3"
    try:
        if root.is_symlink() or path.is_symlink() or not path.is_file():
            return "За сегодня по UTC нет доступной резервной копии."
        with closing(_readonly(path)) as db:
            verify_database(db)
        return f"Копия SQLite за {day} UTC проверена. Целостность и связи таблиц в порядке. Восстановление не запускалось."
    except (OSError,RuntimeError,sqlite3.Error):
        return "Не удалось подтвердить целостность копии. Рабочая база не изменена."


def _commit(payload,sha):
    body = {"branch":{"repositoryNameWithOwner":_REPO,"branchName":_BRANCH},
            "expectedHeadOid":sha,"message":{"headline":"Build standalone Linevia CRM from verified template"},
            "fileChanges":{"additions":[{"path":TARGET,"contents":base64.b64encode(payload).decode()}]}}
    conn = http.client.HTTPSConnection("api.github.com",timeout=12)
    try:
        conn.request("POST","/graphql",json.dumps({"query":MUTATION,"variables":{"input":body}}).encode(),
                     {"Authorization":"Bearer "+os.environ["SKYNET_GITHUB_TOKEN"],"User-Agent":"Skynet-Linevia",
                      "Content-Type":"application/json"})
        response = conn.getresponse()
        if response.status!=200:
            raise ValueError
        data = json.loads(response.read(65537))
        if data.get("errors"):
            raise ValueError
        oid = data["data"]["createCommitOnBranch"]["commit"]["oid"]
        if not re.fullmatch("[0-9a-f]{40}",oid):
            raise ValueError
        return oid
    finally:
        conn.close()


def handle(store,settings,owner,phrase):
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError
    if phrase in {"проверь резервную копию","проверь бэкап","проверь резервную копию на railway","/backupcheck"}:
        return verify_backup(store)
    if phrase in {"проверь railway","проверь рилвэй","статус railway","проверь github","/runtime"}:
        return runtime(store)
    confirm = re.fullmatch(r"подтверждаю github ([a-f0-9]{12})",phrase)
    if not confirm and phrase not in {"подготовь коммит linevia","собери linevia для github","/release"}:
        return None
    sha = installed_revision()
    if store.is_paused() or not sha or os.getenv("RAILWAY_GIT_BRANCH")!=_BRANCH:
        return "Проверь паузу и версию рабочей ветки. Коммит не создан."
    payload = product(store,owner)
    if not payload:
        return "Сначала запусти сборку фразой «Строй Скайнет»."
    digest = hashlib.sha256(payload).hexdigest()
    source = Path(__file__).resolve().parents[1]/TARGET
    if source.is_file() and source.read_bytes()==payload:
        return "В установленной версии Linevia уже совпадает со сборкой."
    summary = f"{_REPO} · {_BRANCH} · база {sha[:12]}\nТолько {TARGET}, {len(payload)} байт, SHA256 {digest}."
    if not os.getenv("SKYNET_GITHUB_TOKEN"):
        return summary+"\n"+access()
    key = f"linevia-release:v1:{owner}"
    with store._db_lock,store.db:
        store.db.execute("BEGIN IMMEDIATE")
        if not confirm:
            code = secrets.token_hex(6)
            store.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",
                             (key,json.dumps([code,sha,digest,time.time()+600])))
            return summary+"\nСначала проверь файл через «Пришли продукт». Коммит может запустить CI и автодеплой. В течение 10 минут напиши «Подтверждаю GitHub "+code+"»."
        row = store.db.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
        expected = json.loads(row[0]) if row else None
        if (not expected or expected[:3]!=[confirm[1],sha,digest] or time.time()>=expected[3]
                or store.is_paused()):
            return "Подтверждение недействительно. Коммит не запрошен."
        store.db.execute("DELETE FROM settings WHERE key=?",(key,))
    try:
        oid = _commit(payload,sha)
    except (ValueError,KeyError,TypeError,AttributeError,OSError,http.client.HTTPException,RecursionError):
        return "GitHub не подтвердил коммит. Проверь ветку перед новой попыткой. Автоповтора нет."
    return f"GitHub подтвердил коммит https://github.com/{_REPO}/commit/{oid}. Установка на сервер не проверена."


def branch_report():
    """Only fixed-origin read access. Never expose remote errors, secrets or arbitrary names."""
    token = os.getenv("SKYNET_GITHUB_TOKEN")
    if not token:
        return "Список веток GitHub не проверен. Доступ к API не настроен."
    try:
        with closing(http.client.HTTPSConnection("api.github.com", timeout=5)) as conn:
            conn.request("GET", f"/repos/{_REPO}/branches?per_page=100",
                         headers={"Authorization":"Bearer "+token, "User-Agent":"Skynet-Director"})
            response = conn.getresponse()
            if response.status != 200:
                return "Список веток GitHub не подтверждён. HTTP "+str(response.status)+"."
            raw = response.read(131073)
            if len(raw)>131072:
                raise ValueError
            rows = json.loads(raw)
            if not isinstance(rows,list) or len(rows)>100:
                raise ValueError
            lines = []
            for row in rows:
                name, sha = row["name"], row["commit"]["sha"]
                from .director_core import SECRET, CONTACT
                if (not re.fullmatch(r"[a-zA-Z0-9_./-]{1,120}",name) or SECRET.search(name)
                        or CONTACT.search(name) or not re.fullmatch("[a-f0-9]{40}",sha)):
                    raise ValueError
                lines.append(f"{name} · {sha[:12]}"+(" · установлена эта версия" if sha==installed_revision() else ""))
            more = " (первая страница, возможны ещё)" if len(rows)==100 else ""
            return f"GitHub · {_REPO} · получено веток — {len(rows)}{more}\n"+"\n".join(lines)
    except (OSError,http.client.HTTPException,ValueError,KeyError,TypeError,RecursionError):
        return "Не удалось проверить список веток GitHub. Данные локальной копии не подтверждают состояние GitHub."
