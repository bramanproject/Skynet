"""Data-only Telegram approvals on the installed main of a public repository.

Keep local entries out of GitHub payloads. They are agenda rows, never worker
jobs. No transport, migration, polling, new privileges or executable fields.
"""
import json
import re
import sqlite3

from .director_core import _REPO, installed_revision

KEY = f"owner-telegram:v1:{_REPO}:main"


def _check(task):
    from .owner_plan import CONTACT, SECRET
    if (not isinstance(task, dict) or set(task) != {"id", "title", "source", "section", "priority", "status"}
            or task["source"] != "telegram" or task["section"] != "tg" or task["status"] != "planned"
            or task["priority"] not in ("urgent", "normal", "later")
            or not re.fullmatch(r"tg-[1-9][0-9]{0,14}", task["id"])
            or not re.fullmatch(r"[а-яА-ЯёЁA-Za-z0-9 ,.!?()–—-]{4,140}", task["title"], re.I)
            or task["title"].strip() != task["title"] or CONTACT.search(task["title"]) or SECRET.search(task["title"])):
        raise ValueError


def _read(store):
    with store._db_lock:
        record = store.db.execute("SELECT value FROM settings WHERE key=?", (KEY,)).fetchone()
    rows = json.loads(record[0]) if record else []
    if not isinstance(rows, list):
        raise ValueError
    for row in rows:
        _check(row)
    if len({row["id"] for row in rows}) != len(rows):
        raise ValueError
    return rows


def _combine(remote, rows):
    existing = {t["id"]: t for t in remote["tasks"]}
    tasks = list(remote["tasks"])
    for row in rows:
        prior = existing.get(row["id"])
        if prior is None:
            tasks.append(row)
        elif any(prior.get(k) != row[k] for k in ("source", "title", "priority", "section")):
            raise ValueError  # Never silently replace an unrelated local approval.
    return dict(remote, tasks=tasks)


def view(store, remote):
    try:
        return _combine(remote, _read(store))
    except sqlite3.Error as error:
        raise ValueError from error


def append(store, owner, sha, remote, task, reviewed):
    from . import mission, owner_plan, plan_pr

    _check(task)
    if (type(owner) is not int or not owner_plan.main_connected() or not sha or installed_revision() != sha
            or plan_pr.head(protected=True) != sha or owner_plan._private_repo()):
        raise ValueError
    # No network calls while holding the write lock. Other processes on the
    # same volume cannot interleave a second approval or revoke during commit.
    with store._db_lock, store.db:
        store.db.execute("BEGIN IMMEDIATE")
        if (not owner_plan.main_connected() or installed_revision() != sha
                or store.is_paused() or not store.chat_access(owner)):
            raise ValueError
        job = owner_plan._review(store, owner, int(task["id"][3:]))
        if job != (task["priority"], reviewed):
            raise ValueError
        rows = _read(store)
        current = _combine(remote, rows)
        if (mission.plan_version(current).hex() != reviewed
                or any(row["id"] == task["id"] for row in current["tasks"])):
            raise ValueError
        payload = json.dumps([*rows, task], ensure_ascii=False)
        if len(payload.encode()) > 1_000_000:
            raise ValueError
        saved = store.db.execute("INSERT INTO settings(key,value) VALUES(?,?) "
                                 "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (KEY, payload))
        if saved.rowcount != 1 or _read(store) != [*rows, task]:
            raise ValueError
