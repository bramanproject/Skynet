"""Data-only owner agenda. No execution of messages, model output or remote code."""
import base64
import http.client
import json
import logging
import os
import re
import time
import sqlite3
from datetime import datetime, timedelta, timezone
from contextlib import closing
from threading import Lock

from .director_core import _BRANCH, _REPO, CONTACT, SECRET

PATH = "skynet_runtime/owner_agenda.json"
RANK = {"direct": -1, "urgent": 0, "normal": 10, "later": 300}
ACTIVE = ("doing", "planned")
PRIORITY_NAMES = dict(direct="из чата", urgent="срочно", normal="обычно", later="позже")
STATE = {"planned": "в плане", "doing": "в работе", "done": "выполнено", "blocked": "нужно решение"}
PLAN_BRANCH = "work/owner-plan"
_LOCK = Lock()
_next = 0
_remote = None


class ReviewedTask(str):
    """Carry local metadata through the worker without including it in the reply."""
    def __new__(cls, reply, version):
        result = super().__new__(cls, reply)
        result.plan_version = version.hex()
        return result


def checked(data):
    if not isinstance(data, dict) or not isinstance(data.get("priorities"), dict) or not isinstance(data.get("reviews"), list):
        raise ValueError
    if not isinstance(data.get("tasks", []), list):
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


_CACHE = f"owner-plan:v1:{_REPO}:{_BRANCH}"


def _cache_key():
    return f"owner-plan:v1:{_REPO}:main" if main_connected() else _CACHE


class _Plan(dict):
    def __init__(self, data, stamp, cached, pending=None):
        super().__init__(data)
        self.stamp = stamp
        self.cached = cached
        self.pending = pending


def visible_tasks(data):
    """A review may veto its own live site row, never grant or redirect approval."""
    withheld = {
        review["id"] for review in data.get("reviews", [])
        if isinstance(review, dict) and isinstance(review.get("id"), str)
        and (review.get("blocked") is True or "duplicate_of" in review)
    }
    return [task for task in data.get("tasks", [])
            if not (task["source"] == "site" and task["status"] in ACTIVE
                    and task["id"] in withheld)]


def _projection(data):
    # Only approved queue fields and recognized horizons, never comments or answers.
    from .agenda import LEVELS, SECTIONS
    return dict(tasks=[{k: row[k] for k in ("id", "source", "priority", "status", "title")}
                       for row in visible_tasks(data)], reviews=[],
                priorities={k: v for k, v in data["priorities"].items()
                            if k in SECTIONS and v in LEVELS})


def _save_projection(store, raw, *, retry_stamp=None):
    """Return only the serialized projection still awaiting a local commit."""
    try:
        with store._db_lock, store.db:
            if retry_stamp is not None:
                # Another process may have saved a newer revision during the outage.
                store.db.execute("BEGIN IMMEDIATE")
                if store.is_paused():
                    return raw
                row = store.db.execute("SELECT value FROM settings WHERE key=?", (_cache_key(),)).fetchone()
                if row and (datetime.fromisoformat(json.loads(row[0])["stamp"])
                            >= datetime.fromisoformat(retry_stamp)):
                    return None
            result = store.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (_cache_key(), raw))
            if result.rowcount != 1:
                raise sqlite3.IntegrityError("Plan projection not saved")
    except (sqlite3.Error, ValueError, TypeError, KeyError, RecursionError, OverflowError):
        logging.getLogger("skynet").warning("Owner plan cache write unavailable")
        return raw
    return None


def _remember(store, sha, data):
    global _remote
    if store is None:
        _remote = data
        return
    if main_connected():
        from .private_agenda import view
        data = view(store, data)
    stamp = store.now()
    raw = json.dumps(dict(sha=sha, stamp=stamp, data=_projection(data)), ensure_ascii=False)
    _remote = _Plan(data, stamp, False, _save_projection(store, raw))
    _remote.revision = sha
    _remote.branch = os.getenv("RAILWAY_GIT_BRANCH")
    from .dev_engine import WAKE
    WAKE.set()


def restore(store):
    """Startup only. No network access and no use of cached data for publication."""
    global _remote
    if not plan_connected():
        return
    with _LOCK:
        try:
            with store._db_lock:
                row = store.db.execute("SELECT value FROM settings WHERE key=?", (_cache_key(),)).fetchone()
            if not row:
                return
            record = json.loads(row[0])
            stamp = record["stamp"]
            when = datetime.fromisoformat(stamp)
            if (not re.fullmatch("[a-f0-9]{40}", record["sha"]) or when.utcoffset() != timedelta(0)
                    or when > datetime.now(timezone.utc)):
                raise ValueError
            data = checked(record["data"])
            if data != _projection(data):
                raise ValueError
            _remote = _Plan(data, stamp, True)
        except (sqlite3.Error, ValueError, TypeError, KeyError, RecursionError, OverflowError):
            logging.getLogger("skynet").warning("Ignoring invalid owner plan cache")


def _notice(data):
    if isinstance(data, _Plan) and data.cached:
        return "сохранённая копия от " + data.stamp[:16].replace("T", " ") + " UTC"
    return ""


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
    return sorted((t for t in visible_tasks(data) if not active or t["status"] in ACTIVE),
                  key=lambda t: (t["status"] not in ACTIVE, RANK[t["priority"]]))


def next_line():
    """Use one representation for live advice and the daily snapshot."""
    data = current()
    if not data:
        return "План владельца · данные недоступны"
    queue = ordered(data)
    note = _notice(data)
    if not queue:
        return "План владельца · Нет активных поручений · "+note if note else ""
    task = queue[0]
    return (f"План владельца · {task['title']} · {PRIORITY_NAMES[task['priority']]} · "
            f"{STATE[task['status']]} · {task['id']} · /agenda" + (" · "+note if note else ""))


def panel():
    data = current()
    rows = ordered(data, False)
    synced = "main и локальная очередь" if main_connected() else "сверен с GitHub"
    lines = ["План владельца · " + (_notice(data) or (synced if _remote is not None else "из сборки"))]
    for t in rows[:15]:
        lines.append(f"{PRIORITY_NAMES[t['priority']]} · {STATE[t['status']]} · {t['title']}")
    if len(rows) > 15:
        remaining = sum(t["status"] in ACTIVE for t in rows[15:])
        lines.append(f"За пределами списка ещё {len(rows)-15}, из них активных {remaining}.")
    if not data:
        lines.append("Данные плана недоступны.")
    elif not any(t["status"] in ACTIVE for t in rows):
        lines.append("Нет активных поручений.")
    if main_connected():
        lines.append("После разбора /approve номер короткое название. В публичном репозитории подтверждение хранится только на сервере. В закрытом плане нужен отдельный PR.")
    elif enabled():
        lines.append("После разбора /approve номер короткое название доступно только для закрытого репозитория.")
    else:
        lines.append("Запись в план для этой версии отключена.")
    return "\n".join(lines)


class MissingRef(ValueError):
    pass


def _request(method, url, body=None):
    with closing(http.client.HTTPSConnection("api.github.com", timeout=8)) as c:
        accept = "application/vnd.github.raw+json" if "/contents/" in url else "application/vnd.github+json"
        c.request(method, url, body, {"Authorization": "Bearer " + os.environ["SKYNET_GITHUB_TOKEN"],
                  "Accept":"application/json" if url=="/graphql" else accept,
                  "Content-Type":"application/json", "User-Agent":"Skynet-Plan"})
        r = c.getresponse()
        if r.status == 404 and method == "GET" and url == f"/repos/{_REPO}/git/ref/heads/{PLAN_BRANCH}":
            raise MissingRef
        if r.status != (201 if method == "POST" and url != "/graphql" else 200):
            raise ValueError
        raw = r.read(1048577)
        if len(raw) > 1048576:
            raise ValueError
        return json.loads(raw)


def _read():
    from .release import _fetch_head
    if os.getenv("RAILWAY_GIT_BRANCH") == "main":
        if not main_connected():
            raise ValueError
        from .plan_pr import head
        status, sha = "read", head()
    else:
        status, sha = _fetch_head()
    if status != "read" or not re.fullmatch("[0-9a-f]{40}",sha):
        raise ValueError
    data = checked(_request("GET", f"/repos/{_REPO}/contents/{PATH}?ref={sha}"))
    if "tasks" not in data:
        raise ValueError
    return sha, data


def main_connected():
    return os.getenv("RAILWAY_GIT_BRANCH") == "main" and bool(os.getenv("SKYNET_GITHUB_TOKEN"))


def plan_connected():
    return enabled() or main_connected()


def director_ready():
    """A live plan may select local checks. It never grants PR permission."""
    if enabled():
        return True
    from .director_core import installed_revision
    revision = installed_revision()
    row = _remote
    if (not main_connected() or not revision or not isinstance(row, _Plan) or row.cached
            or getattr(row, "branch", None) != "main" or getattr(row, "revision", None) != revision):
        return False
    try:
        age = datetime.now(timezone.utc) - datetime.fromisoformat(row.stamp)
        if not timedelta() <= age < timedelta(minutes=15):
            return False
    except (TypeError, ValueError, OverflowError):
        return False
    from . import dev_engine
    return dev_engine.installed_pilots(revision, row.stamp)


def enabled():
    """Legacy director permissions stay separate from plan synchronization."""
    return os.getenv("RAILWAY_GIT_BRANCH")==_BRANCH and bool(os.getenv("SKYNET_GITHUB_TOKEN"))


def refresh(store):
    global _next, _remote
    if not plan_connected() or store.is_paused() or time.monotonic() < _next:
        return
    with _LOCK:
        _next = time.monotonic()+300
        try:
            sha, data = _read()
            _remember(store, sha, data)
            logging.getLogger("skynet").info("Owner agenda synced revision=%s tasks=%d",sha[:12],len(data.get("tasks",[])))
        except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, RecursionError):
            if isinstance(_remote, _Plan):
                _remote = _Plan(_remote, _remote.stamp, True, _remote.pending)
                if _remote.pending is not None:
                    _remote.pending = _save_projection(store, _remote.pending, retry_stamp=_remote.stamp)
            logging.getLogger("skynet").warning("Owner agenda sync unavailable, previous plan retained")


def _existing_approval(store, sha, data, task):
    """Resolve an approval only from a freshly read plan, never from the cache."""
    for existing in data["tasks"]:
        if existing["id"] != task["id"]:
            continue
        _remember(store, sha, data)
        # Status and the current question may have changed since approval.
        if any(existing.get(k) != task.get(k) for k in ("source", "section", "title", "priority")):
            return "Поручение с этим номером не совпадает с подтверждением. Повторной записи не было. /agenda"
        state = STATE.get(existing.get("status"))
        return "Это поручение уже есть в плане." + (f" Статус — {state}. /agenda" if state else "")
    return None


def _private_repo():
    repo = _request("GET", "/repos/" + _REPO)
    if not isinstance(repo, dict) or repo.get("full_name") != _REPO or type(repo.get("private")) is not bool:
        raise ValueError
    return repo["private"]


def _commit(branch, sha, raw, *, store=None, owner=None):
    from .release import MUTATION
    if os.getenv("RAILWAY_GIT_BRANCH") == "main":
        if not main_connected() or branch != PLAN_BRANCH:
            raise ValueError
    elif not enabled() or branch != _BRANCH or branch in ("main", "dev"):
        raise ValueError
    # Visibility can change between selecting the route and sending a plan.
    if not _private_repo():
        raise ValueError
    if owner is not None and (store is None or store.is_paused() or not store.chat_access(owner)):
        raise ValueError
    if branch == PLAN_BRANCH:
        from .director_core import installed_revision
        if not main_connected() or installed_revision() != sha:
            raise ValueError
    elif not enabled():
        raise ValueError
    change = {"branch":{"repositoryNameWithOwner":_REPO,"branchName":branch},
              "expectedHeadOid":sha,"message":{"headline":"Record approved owner task"},
              "fileChanges":{"additions":[{"path":PATH,"contents":base64.b64encode(raw).decode()}]}}
    body = json.dumps({"query":MUTATION,"variables":{"input":change}}).encode()
    result = _request("POST", "/graphql", body)
    if not isinstance(result, dict) or result.get("errors"):
        raise ValueError
    oid = result["data"]["createCommitOnBranch"]["commit"]["oid"]
    if not re.fullmatch("[a-f0-9]{40}", oid):
        raise ValueError
    return oid


def _publish(task, *, store=None, reviewed_plan=None, owner=None):
    with _LOCK:
        sha, remote = _read()
        main = main_connected()
        if main:
            from . import private_agenda
            data = private_agenda.view(store, remote)
        else:
            data = remote
        existing = _existing_approval(store, sha, data, task)
        if existing:
            return existing
        # Resolve a lost acknowledgement first. Only a new write requires
        # the reviewed content on the exact HEAD used for expectedHeadOid.
        from .mission import plan_version
        if reviewed_plan != plan_version(data).hex():
            _remember(store, sha, data)
            return ("План изменился или версия разбора неизвестна. Записи не было. "
                    "Проверь /agenda и заново отправь поручение на разбор.")
        if main and not _private_repo():
            private_agenda.append(store, owner, sha, remote, task, reviewed_plan)
            _remember(store, sha, remote)
            return "Поручение добавлено в приватный план на сервере. Запуска и отправки в GitHub не было. /agenda"
        # A later change of repository visibility must never export local rows.
        data = dict(remote, tasks=[*remote["tasks"], task])
        raw = json.dumps(checked(data), ensure_ascii=False, indent=2).encode()
        if len(raw)>1000000:
            raise ValueError
        if main:
            from .plan_pr import propose
            return propose(store, owner, sha, data, raw)
        if owner is not None and (store.is_paused() or not store.chat_access(owner) or not enabled()):
            return "Диалог выключен или действует пауза. Запись не запрошена."
        try:
            oid = _commit(_BRANCH, sha, raw, store=store, owner=owner)
        except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError):
            # The server may have committed before the response was lost.
            # Read once under the same lock. Never repeat the mutation here.
            latest_sha, latest = _read()
            existing = _existing_approval(store, latest_sha, latest, task)
            if existing:
                return existing
            raise
        _remember(store, oid, data)
        return "Поручение добавлено в план GitHub. Выполнение проверяется отдельно. /agenda"


def _review(store, owner, n):
    with store._db_lock:
        row = store.db.execute("SELECT priority,payload FROM jobs WHERE id=? AND owner_telegram_user_id=? AND kind='deepseek_chat' AND status='done' AND result LIKE ?",
                               (n,owner,f"Разбор поручения #{n} · %")).fetchone()
    payload = json.loads(row[1]) if row else {}
    if not row or row[0] not in (0,10,300) or {0:"срочно",10:"обычно",300:"позже"}[row[0]] != payload.get("owner_task"):
        return None
    return {0:"urgent",10:"normal",300:"later"}[row[0]], payload.get("reviewed_plan")


def handle(store, settings, owner, text):
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError
    if text.casefold() in ("/agenda","мой план","план владельца"):
        return panel()
    if text.split(maxsplit=1)[0].casefold()!="/approve":
        return None
    match = re.fullmatch(r"/approve +([1-9][0-9]{0,14}) +([а-яА-ЯёЁA-Za-z0-9 ,.!?()–—-]{4,140})",text,re.I)
    if not match or SECRET.search(match[2]) or CONTACT.search(match[2]):
        return "После разбора напиши /approve номер краткое название без контактов, ключей и ссылок."
    n = int(match[1])
    if store.is_paused() or not store.chat_access(owner):
        return "Диалог выключен или действует пауза."
    review = _review(store, owner, n)
    if not review:
        return "Нужен завершённый разбор поручения. Проверь /tasks."
    if not plan_connected():
        return "Нет подключения к рабочей ветке GitHub."
    try:
        return _publish(dict(id=f"tg-{n}",title=match[2].strip(),source="telegram",section="tg",
                             priority=review[0],status="planned"),
                        store=store, reviewed_plan=review[1], owner=owner)
    except (sqlite3.Error, OSError, http.client.HTTPException, ValueError, TypeError, KeyError, RecursionError):
        return "Запись не подтверждена. Проверь /agenda и повтори с тем же номером."
