"""Explicit private analytical tasks. Drafts have no execution privileges."""
from datetime import datetime, timedelta
import json
import re

from .direct_chat import CONTACT, SECRET, ready

LEVELS = {"срочно": 0, "обычно": 10, "позже": 300}
PROMPT = ("Какой приоритет у поручения? Ответь «срочно», «обычно» или «позже». "
          "Срочное идёт перед обычными в личной очереди. Фон продолжает работать. "
          "На выбор 15 минут. Отмена — «отмена».")
EXPLICIT = re.compile(r"^(?:/task\b|задача\s*:|поручение\s*:|поставь задачу\b)\s*(.*)$",re.I|re.S)


def expire(store):
    with store._db_lock, store.db:
        rows = store.db.execute("SELECT key,value FROM settings WHERE key GLOB 'owner-draft:v1:*'").fetchall()
        for key,value in rows:
            if json.loads(value)["until"]<=store.now():
                store.db.execute("DELETE FROM settings WHERE key=? AND value=?", (key,value))


def handle(store, settings, owner, mid, text):
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError
    request = EXPLICIT.fullmatch(text)
    answer = text.casefold().strip(" .!")
    explicit_choice = answer.startswith("/priority ")
    if explicit_choice:
        answer = answer.split(maxsplit=1)[1]
    key = f"owner-draft:v1:{owner}"
    with store._db_lock, store.db:
        store.db.execute("BEGIN IMMEDIATE")
        row = store.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        draft = json.loads(row[0]) if row else None
        now = store.now()
        if draft and (now >= draft["until"] or not store.chat_access(owner) or answer=="/ai off"):
            store.db.execute("DELETE FROM settings WHERE key=?", (key,))
            if answer in (*LEVELS,"отмена"):
                return "Поручение устарело или диалог отключён. Задача не запущена."
            draft = None
        if not request and answer in (*LEVELS,"отмена") and not draft:
            return "Нет активного поручения. Напиши «Задача: текст»."
        if not request and not (draft and answer in (*LEVELS,"отмена")):
            return "Нет активного поручения или неверный приоритет." if explicit_choice else None
        if request:
            body = request[1].lstrip(": ").strip()
            if not body or len(body)>4000 or SECRET.search(body) or CONTACT.search(body):
                return "Напиши «Задача: текст» до 4000 символов без секретов и контактов."
            if not ready(settings) or not store.chat_access(owner) or store.is_paused():
                return "Личный диалог выключен или очередь на паузе. Поручение не сохранено."
            if draft:
                return "Сначала выбери приоритет предыдущего поручения или отмени его. Новое не сохранено. "+PROMPT
            if store.db.execute("SELECT 1 FROM jobs WHERE idempotency_key=?",
                                (f"telegram:{owner}:{mid}",)).fetchone():
                return "Это поручение уже было поставлено в очередь."
            draft = dict(mid=mid, text=body, until=(datetime.fromisoformat(now)+timedelta(minutes=15)).isoformat())
            store.db.execute("INSERT INTO settings VALUES(?,?)",(key,json.dumps(draft,ensure_ascii=False)))
            return PROMPT
        if mid <= draft["mid"]:
            return "Этот ответ старше поручения. "+PROMPT
        if answer=="отмена":
            store.db.execute("DELETE FROM settings WHERE key=?", (key,))
            return "Поручение отменено."
        if store.is_paused() or not ready(settings):
            return "Пауза или диалог недоступен. Задача не запущена."
        payload = dict(telegram_chat_id=owner,telegram_user_id=owner,text=draft["text"], owner_task=answer)
        # Consume and queue in one transaction, including across concurrent pollers.
        cur = store.db.execute(
            "INSERT INTO jobs(kind,payload,created_at,lane,priority,idempotency_key,owner_telegram_user_id,max_attempts) "
            "VALUES('deepseek_chat',?,?,'core',?,?,?,1)",
            (json.dumps(payload,ensure_ascii=False),now,LEVELS[answer],f"telegram:{owner}:{draft['mid']}",owner))
        store.db.execute("DELETE FROM settings WHERE key=?", (key,))
        return f"Поручение #{cur.lastrowid} · {answer}. Подготовлю ответ в чате. Внешних действий нет."
