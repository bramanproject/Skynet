"""Data-only owner agenda. No execution of messages, model output or remote code."""
import base64
import http.client
import json
import logging
import os
import re
import time
from contextlib import closing
from threading import Lock

from .director_core import _BRANCH, _REPO, CONTACT, SECRET

PATH = "skynet_runtime/owner_agenda.json"
RANK = {"direct": -1, "urgent": 0, "normal": 10, "later": 300}
ACTIVE = ("doing", "planned")
PRIORITY_NAMES = dict(direct="из чата", urgent="срочно", normal="обычно", later="позже")
STATE = {"planned": "в плане", "doing": "в работе", "done": "выполнено", "blocked": "нужно решение"}
_LOCK = Lock()
_next = 0
_remote = None


def checked(data):
    if not isinstance(data, dict) or not isinstance(data.get("priorities"), dict) or not isinstance(data.get("reviews"), list):
        raise ValueError
    seen = set()
    for t in data.get("tasks", []):
        if (not isinstance(t, dict) or t.get("source") not in ("chat", "site", "telegram")
                or t.get("status") not in STATE or t.get("priority") not in RANK
                or (t["priority"] == "direct") != (t["source"] == "chat")
                or not re.fullmatch(r"[a-z0-9_-]{1,64}", t["id"]) or t["id"] in seen
                or not re.fullmatch(r"[^\x00-\x1f]{1,160}", t["title"])):
            raise ValueError
        seen.add(t["id"])
    return data


def current():
    from .agenda import FILE
    if _remote is not None:
        return _remote
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        data.setdefault("reviews", [])
        return checked(data)
    except (ValueError, TypeError, KeyError, OSError, AttributeError):
        return {}


def ordered(data, active=True):
    return sorted((t for t in data.get("tasks", []) if not active or t["status"] in ACTIVE),
                  key=lambda t: (t["status"] not in ACTIVE, RANK[t["priority"]]))


def next_line():
    """Use one representation for live advice and the daily snapshot."""
    data = current()
    if not data:
        return "План владельца · данные недоступны"
    queue = ordered(data)
    if not queue:
        return ""
    task = queue[0]
    return (f"План владельца · {task['title']} · {PRIORITY_NAMES[task['priority']]} · "
            f"{STATE[task['status']]} · {task['id']} · /agenda")


def panel():
    data = current()
    rows = ordered(data, False)
    lines = ["План владельца · " + ("сверен с GitHub" if _remote is not None else "из сборки")]
    for t in rows[:15]:
        lines.append(f"{PRIORITY_NAMES[t['priority']]} · {STATE[t['status']]} · {t['title']}")
    if len(rows) > 15:
        remaining = sum(t["status"] in ACTIVE for t in rows[15:])
        lines.append(f"За пределами списка ещё {len(rows)-15}, из них активных {remaining}.")
    if not data:
        lines.append("Данные плана недоступны.")
    elif not any(t["status"] in ACTIVE for t in rows):
        lines.append("Нет активных поручений.")
    lines.append("Задача: текст — анализ с выбором приоритета. После ответа /approve номер короткое название — добавить в приватный план GitHub только название.")
    return "\n".join(lines)


def _request(method, url, body=None):
    with closing(http.client.HTTPSConnection("api.github.com", timeout=8)) as c:
        c.request(method, url, body, {"Authorization": "Bearer " + os.environ["SKYNET_GITHUB_TOKEN"],
                  "Accept":"application/vnd.github.raw+json" if method=="GET" else "application/json",
                  "Content-Type":"application/json", "User-Agent":"Skynet-Plan"})
        r = c.getresponse()
        if r.status != 200:
            raise ValueError
        raw = r.read(1048577)
        if len(raw) > 1048576:
            raise ValueError
        return json.loads(raw)


def _read():
    from .release import _fetch_head
    status, sha = _fetch_head()
    if status != "read" or not re.fullmatch("[0-9a-f]{40}",sha):
        raise ValueError
    return sha, checked(_request("GET", f"/repos/{_REPO}/contents/{PATH}?ref={sha}"))


def enabled():
    return os.getenv("RAILWAY_GIT_BRANCH")==_BRANCH and bool(os.getenv("SKYNET_GITHUB_TOKEN"))


def refresh(store):
    global _next, _remote
    if not enabled() or store.is_paused() or time.monotonic() < _next:
        return
    with _LOCK:
        _next = time.monotonic()+300
        try:
            sha, data = _read()
            _remote = data
            logging.getLogger("skynet").info("Owner agenda synced revision=%s tasks=%d",sha[:12],len(data.get("tasks",[])))
        except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, RecursionError):
            logging.getLogger("skynet").warning("Owner agenda sync unavailable, previous plan retained")


def _publish(task):
    global _remote
    with _LOCK:
        sha, data = _read()
        if any(t["id"]==task["id"] for t in data.get("tasks",[])):
            _remote = data
            return "Это поручение уже есть в плане."
        from .release import MUTATION
        data.setdefault("tasks",[]).append(task)
        raw = json.dumps(checked(data), ensure_ascii=False, indent=2).encode()
        if len(raw)>1000000:
            raise ValueError
        change = {"branch":{"repositoryNameWithOwner":_REPO,"branchName":_BRANCH},
                  "expectedHeadOid":sha,"message":{"headline":"Record approved owner task"},
                  "fileChanges":{"additions":[{"path":PATH,"contents":base64.b64encode(raw).decode()}]}}
        result = _request("POST","/graphql",json.dumps({"query":MUTATION,"variables":{"input":change}}).encode())
        if result.get("errors") or not re.fullmatch("[a-f0-9]{40}",result["data"]["createCommitOnBranch"]["commit"]["oid"]):
            raise ValueError
        _remote = data
        return "Поручение добавлено в план GitHub. Выполнение проверяется отдельно. /agenda"


def handle(store, settings, owner, text):
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError
    if text.casefold() in ("/agenda","мой план","план владельца"):
        return panel()
    if text.split(maxsplit=1)[0].casefold()!="/approve":
        return None
    match = re.fullmatch(r"/approve +([1-9][0-9]{0,14}) +([а-яА-ЯёЁA-Za-z0-9 ,.!?()–—-]{4,140})",text,re.I)
    if not match or SECRET.search(match[2]) or CONTACT.search(match[2]):
        return "Для приватного плана GitHub напиши /approve номер краткое название без контактов, ключей и ссылок."
    n = int(match[1])
    if store.is_paused() or not store.chat_access(owner):
        return "Диалог выключен или действует пауза."
    with store._db_lock:
        row = store.db.execute("SELECT priority,payload FROM jobs WHERE id=? AND owner_telegram_user_id=? AND kind='deepseek_chat' AND status='done' AND result LIKE ?",
                               (n,owner,f"Разбор поручения #{n} · %")).fetchone()
    if not row or {0:"срочно",10:"обычно",300:"позже"}.get(row[0],"") != json.loads(row[1]).get("owner_task") or row[0] not in (0,10,300):
        return "Нужен завершённый разбор поручения. Проверь /tasks."
    if not enabled():
        return "Нет подключения к рабочей ветке GitHub."
    try:
        return _publish(dict(id=f"tg-{n}",title=match[2].strip(),source="telegram",section="tg",
                             priority={0:"urgent",10:"normal",300:"later"}[row[0]],status="planned"))
    except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, RecursionError):
        return "Запись не подтверждена. Проверь /agenda и повтори с тем же номером."
