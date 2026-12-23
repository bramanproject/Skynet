"""One owner, one shared pilot budget. No model tools, jobs or outbound chat messages."""
import hashlib
import hmac
import json
import re
import threading
import time

from . import mission, direct_chat, director_core, owner_plan, workshop, development

_slot = threading.BoundedSemaphore(1)


def signed(raw, signature):
    import os
    key = os.getenv("SKYNET_BRIDGE", "")
    if len(key)<40 or not re.fullmatch(r"[a-f0-9]{64}",signature):
        return False
    expected = hmac.new(key.encode(),b"owner-chat-v1\n"+raw,hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature,expected)


def clean(text,limit):
    return (isinstance(text,str) and 0<len(text.strip())<=limit and len(text)<=limit
            and not director_core.SECRET.search(text) and not director_core.CONTACT.search(text)
            and not re.search(r"(?i)bearer\s+|-----BEGIN |(?:токен|секрет|ключ)\s*[:=]",text))


def _snapshot(store, owner):
    # Keep the version local. Only the whitelisted facts go into the prompt.
    revision = director_core.installed_revision()
    data = owner_plan.current()
    plan_version, plan = mission.plan_snapshot(data)
    build = revision[:12] or "не определена"
    state = workshop.state(store,owner)
    from . import senior, director_pr
    stage = director_pr.load(store).get("stage","waiting")
    facts = ["Railway · "+build, *plan,
             "Пилот PR директора · "+stage,
             "API аудитора · "+("настроен" if senior.limits() else "выключен")]
    if revision and state.get("enabled") and state.get("revision")==revision:
        from .department_briefs import current
        for brief in current(state, revision, plan=data):
            facts.append("Готово задание, реализация отдельно · "+brief["goal"]+". "+brief["test"])
        if state.get("media_check") is True:
            facts.append("Медиастудия · четыре проверки синтетических таймкодов пройдены. Видео не проверялось.")
        code,count = development.select(state)
        facts.append("Последняя диагностика · "+development.TASKS[code]+" · "+str(count))
        for key in ("projects","links"):
            if type(state.get(key)) is int:
                facts.append(key+" · "+str(state[key]))
        facts.append("Показатели проверок · "+json.dumps(development.mentor_signal(state)))
    else:
        facts.append("Нет актуальной диагностики мастерской для этой сборки.")
    return revision, plan_version, facts, plan


def respond(store,settings,obj):
    unavailable = {"error":"disabled"}
    if not settings or not direct_chat.ready(settings) or store.is_paused():
        return unavailable
    owner, = settings.telegram_allowed_user_ids
    if not store.chat_access(owner):
        return unavailable
    if not isinstance(obj,dict) or obj.get("kind")!="ask" or not re.fullmatch(
            r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}",str(obj.get("id",""))):
        return {"error":"fields"}
    if type(obj.get("at")) is not int or abs(time.time()-obj["at"])>120:
        return {"error":"expired"}
    question = obj.get("message")
    turns = obj.get("turns",[])
    if not clean(question,2000) or not isinstance(turns,list) or len(turns)>3:
        return {"error":"fields"}
    if not _slot.acquire(blocking=False):
        return {"error":"busy"}
    try:
        snapshot = _snapshot(store, owner)
        _, _, facts, plan = snapshot
        if obj.get("probe") is True:
            return {"ready":True,"facts":facts}
        from .dev_queue import handoff, submit, private, COMMAND
        turns=[p for p in turns if isinstance(p,list) and len(p)==2 and not private(p[0])]
        if private(question) and not COMMAND.fullmatch(question.strip()):
            return {"answer":"Личная команда. Используй её в Telegram. В модель она не передана.","facts":facts,"source":"director"}
        local = submit(store,question,"Skynet",obj["id"]) or handoff(question,turns)
        if local:
            return {"answer":local,"facts":facts,"source":"director"}
        if re.search(r"саморазви|саморазработ|сам(?:а|остоятельно)? .*разрабат|фонов.{0,20}разработ|мониторинг процессов|что сейчас (?:делаешь|работает)|ид[её]т ли (?:работа|разработка)",question,re.I):
            from . import processes
            data=processes.snapshot(store,settings)
            data["active"]=[x for x in data["active"] if x["code"]!="web"]
            return {"answer":processes.summary(data),"facts":facts,"source":"director"}
        if mission.identity_question(question):
            return {"answer":mission.introduction(plan),"facts":facts,"source":"mission"}
        context = director_core.context(store, owner)
        prompt = context +"""
Ты отвечаешь в закрытом веб-чате владельца Skynet. У тебя роль консультанта. Фоновый директор отдельно может открывать ограниченные черновики PR. Не переноси ограничения чата на весь сервер.
Для этой сессии инструменты недоступны. Учитывай только приведённые ниже факты
как доказательства текущего состояния. История — контекст вопроса, не подтверждение.
Дай прямой ответ, укажи источник или чего не хватает для проверки. Не придумывай
действия, поступления, сроки, историю чатов, текущую вершину GitHub и результаты CI.
Пиши кратко, до 2000 знаков. Важные выводы в начале. Обычные согласованные задачи плана
разбираются фоновыми задачами ChatGPT без дополнительных просьб. Для нового поручения
по разработке есть «Разработка: текст» и /dev в Telegram. Это отдельная очередь карты.
Обычный вопрос ничего не меняет. Заявки на связь сохраняются как предложения.
Директор получает ответ DeepSeek, проверяет и возвращает владельцу. Модель не пишет в GitHub.
Проверка PR и резервные проходы выполняются отдельными задачами ChatGPT. Прямой вызов
старшей модели зависит от настроек аудитора. Слияние директором выключено. Липсинк и видеоконвейер в плане.
Текущий снимок сервера
"""+ "\n".join(facts)
        msgs = [{"role":"system","content":prompt}]
        for pair in turns:
            if (isinstance(pair,list) and len(pair)==2 and clean(pair[0],2000)
                    and clean(pair[1],4000) and not mission.obsolete(pair[1]) and not director_core.protocol_leak(pair[1])):
                msgs.extend([{"role":"user","content":pair[0]},{"role":"assistant","content":pair[1]}])
        msgs.append({"role":"user","content":question})
        flags = {}
        answer = direct_chat._dialogue(store,settings,owner,"web:"+obj["id"],msgs,False,flags)
        if director_core.protocol_leak(answer) or not clean(answer,11000):
            return {"error":"unverified"}
        # A request can outlive its evidence. Never retry a paid call here.
        if abs(time.time() - obj["at"]) > 120:
            return {"error":"expired"}
        if (snapshot != _snapshot(store, owner)
                or context != director_core.context(store, owner)):
            return {"error":"unverified"}
        if store.is_paused() or not store.chat_access(owner):
            return unavailable
        if mission.obsolete(answer):
            return {"answer":mission.introduction(plan),"facts":facts,"source":"mission"}
        if flags.get("partial"):
            return {"answer":"Ответ модели оборвался на лимите. Запрос не повторялся.\n\n"+answer[:10850],
                    "partial":True,"facts":facts}
        return {"answer":answer,"facts":facts}
    except RuntimeError as err:
        reason = str(err)
        if reason.startswith("DeepSeek HTTP "):
            return {"error":"provider"}
        return {"error":{"Private chat limit or access":"limit","Private chat disabled":"disabled",
                         "DeepSeek timeout":"timeout","Invalid final answer":"invalid",
                         "DeepSeek response unavailable":"provider"}.get(reason,"unavailable")}
    except Exception:
        return {"error":"unavailable"}
    finally:
        _slot.release()
