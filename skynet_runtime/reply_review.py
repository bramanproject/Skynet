"""Owner-only response checks. Button data cannot carry commands or grant access."""
import hashlib
import json
import logging
import re
import secrets
import time
from . import director_core, director_pr, mission, owner_plan

LOG = logging.getLogger("skynet")
QUERY = "Разбор приостановлен."
REASONS = {
    "mission": "Ответ сузил миссию компании до продаж",
    "mode": "Ответ о разработке расходится с режимом директора",
    "protocol": "В ответ попала служебная разметка",
    "owner": "Владелец отметил несоответствие ответа плану",
}


def mode(store, owner):
    if director_pr.write_allowed(store, owner):
        return "pr"
    if store.is_paused() or not director_pr.policy(store, owner):
        return "stop"
    return "local"


def status(store, owner):
    live = mode(store, owner)
    summary = {"pr":"Режим PR включён. Директор может готовить черновики в отдельных ветках.",
               "stop":"Разработка приостановлена. Новые ветки не создаются.",
               "local":"Доступны только локальные проверки. Создание PR сейчас недоступно."}
    return summary[live] + " Автоматическое слияние выключено. Текущие этапы — /processes."


def repair(store, reason):
    """Deduplicate by installed revision and failure class. No chat text leaves the server."""
    from . import owner_cycle
    revision = director_core.installed_revision()
    if not revision or store.is_paused():
        return False
    uid = "dev-"+hashlib.sha256(("reply-v1:"+revision+":"+reason).encode()).hexdigest()[:24]
    key = "reply-incident:"+reason
    with store._db_lock:
        row=store.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if row and row[0]==uid:
            return True
        if not owner_cycle.put(store,uid,"request","Разработка · "+uid,
                REASONS[reason]+". Проверить обработчик Telegram на синтетическом примере, "
                "добавить тест, сверить результат с текущим планом и режимом. Версия "+revision[:12]+".","Telegram"):
            return False
        with store.db:
            store.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",(key,uid))
    LOG.info("ReplyReview v1 incident=%s ticket=%s",reason,uid)
    return True


def check(store, owner, text):
    # Observe the actual answer, including local command replies, before transmission.
    reason=None
    if director_core.protocol_leak(text):
        reason="protocol"
        text=director_core.safe_reply(text)
    elif mission.obsolete(text):
        reason="mission"
        text=mission.introduction(mission.plan_snapshot(owner_plan.current())[1])
    elif re.search(r"(?i)^(?:режим (?:разработки )?pr (?:включ[её]н|выключен)|разработка приостановлена\.)",text):
        live=mode(store,owner)
        claim=re.match(r"(?i)^режим (?:разработки )?pr включ[её]н",text)
        if bool(claim)!=(live=="pr") or (text.casefold().startswith("разработка приостановлена.") and live!="stop"):
            reason="mode"
            text=status(store,owner)
    if reason:
        LOG.warning("ReplyReview v1 corrected=%s",reason)
        try:
            repair(store,reason)
        except Exception as exc:
            LOG.warning("ReplyReview intake deferred type=%s",type(exc).__name__)
    return text


def format_question(query):
    parts=[p.strip() for p in query.split("|")]
    if (len(parts)==3 and 0<len(parts[0])<=740 and all(0<len(p)<=50 and "\n" not in p for p in parts[1:])
            and parts[1]!=parts[2]):
        return parts[0]+"\nА · "+parts[1]+"\nБ · "+parts[2]
    return query[:1100]


def keyboard(store,owner,jid,body):
    """Static choices only. Never interpret model-generated actions."""
    token=secrets.token_hex(12)
    question=body.startswith(QUERY)
    choices=(("plan","Сверить с планом"),("later","Отложить")) if question else (
             ("ok","По плану"),("review","Проверить ответ"))
    if question and re.search(r"\nА · [^\n]{1,50}\nБ · [^\n]{1,50}\nВыбери кнопкой",body):
        choices=(("a","Вариант А"),("b","Вариант Б"),("later","Отложить"))
    stamp=mission.plan_snapshot(owner_plan.current())[0].hex()
    with store._db_lock,store.db:
        now=int(time.time())
        if question:
            row=store.db.execute("SELECT payload FROM jobs WHERE id=? AND owner_telegram_user_id=? AND kind='deepseek_chat'", (jid,owner)).fetchone()
            expected=json.loads(row[0]).get("reviewed_plan") if row else None
            if expected and expected!=stamp:
                choices=(("plan","Сверить с планом"),("later","Отложить"))
            stamp=expected or stamp
        store.db.execute("DELETE FROM settings WHERE key GLOB 'reply-button:*' AND json_extract(value,'$.until')<?",(now,))
        store.db.execute("INSERT INTO settings VALUES(?,?)",("reply-button:"+token,json.dumps(
            dict(owner=owner,jid=jid,until=now+86400,stamp=stamp,actions=[k for k,_ in choices]))))
    return json.dumps({"inline_keyboard":[[dict(text=label,callback_data="rv:"+token+":"+k)
                                            for k,label in choices]]},ensure_ascii=False)


def handle(bot, query):
    if not isinstance(query,dict):
        return
    sender=query.get("from") or {}
    msg=query.get("message") or {}
    chat=msg.get("chat") or {}
    owner=sender.get("id")
    found=re.fullmatch(r"rv:([0-9a-f]{24}):(plan|later|ok|review|a|b)",str(query.get("data","")))
    if (type(owner) is not int or owner not in bot.s.telegram_allowed_user_ids or sender.get("is_bot")
            or chat.get("type")!="private" or chat.get("id")!=owner or not found or not query.get("id")
            or msg.get("forward_origin") or msg.get("forward_date")):
        return
    key,action="reply-button:"+found[1],found[2]
    store=bot.store
    valid=False
    with store._db_lock,store.db:
        store.db.execute("BEGIN IMMEDIATE")
        row=store.db.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
        if row:
            ticket=json.loads(row[0])
            jid=ticket["jid"]
            if (ticket["owner"]==owner and ticket["until"]>time.time() and action in ticket["actions"]
                    and store.db.execute("""SELECT 1 FROM jobs WHERE id=? AND owner_telegram_user_id=?
                        AND kind='deepseek_chat' AND status='done'""",(jid,owner)).fetchone()):
                store.db.execute("DELETE FROM settings WHERE key=?",(key,))
                valid=True
                if action in ("a","b"):
                    if mission.plan_snapshot(owner_plan.current())[0].hex()!=ticket["stamp"]:
                        valid=False
                    else:
                        # Keep a local preference only. Never feed callback text to a tool.
                        valid=bool(store.db.execute("INSERT OR IGNORE INTO settings VALUES(?,?)",
                            ("reply-choice:"+str(jid),action)).rowcount)
    note="Эта кнопка устарела или уже использована."
    if valid:
        if action in ("ok","review"):
            store.rate_dialogue(owner,jid,"+" if action=="ok" else "-")
            note="Оценка сохранена."
            if action=="review":
                note=("Проверка в очереди. Текст переписки остался на сервере." if repair(store,"owner")
                      else "Оценка сохранена. Очередь разработки недоступна.")
        elif action in ("a","b"):
            note="Выбран вариант "+("А" if action=="a" else "Б")+f" для задачи №{jid}. Выбор записан локально. Никаких прав не выдано."
        elif action=="later":
            note="Отложено. Действия по поручению не запускались."
        else:
            note="Показываю текущий план."
            current,facts=mission.plan_snapshot(owner_plan.current())
            head="План обновился." if current.hex()!=ticket["stamp"] else "Актуальный план."
            bot.send(owner,head+" Поручение остаётся на паузе.\n"+status(store,owner)+"\n"+"\n".join(facts))
    bot._api("answerCallbackQuery",{"callback_query_id":query["id"],"text":note,"show_alert":"true"})
