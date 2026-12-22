"""Private read-only DeepSeek pilot, independent of funded background jobs."""
import http.client
import json
import logging
import re
from datetime import datetime, timezone
from . import mission, owner_plan
from .director_core import SECRET, CONTACT, context, protocol_leak, safe_reply

MODEL = "deepseek-flash"
def ready(settings):
    return bool(getattr(settings, "deepseek_key", "") and len(settings.telegram_allowed_user_ids) == 1
                and not settings.funded_model_ready)


def control(store, settings, owner, action):
    if action == "off":
        store.set_chat_access(owner, False)
        return "Диалог отключён. Уже отправленный запрос может завершиться."
    if not ready(settings):
        return ("Личный ИИ выключен. Не хватает ключа DEEPSEEK_API_KEY в Railway."
                if not getattr(settings, "deepseek_key", "") else
                "Для диалога нужен один владелец и выключенный фоновый ИИ.")
    if action == "on":
        store.set_chat_access(owner, True)
    until = store.chat_access(owner)
    from .deepseek_exam import moscow
    total, daily = store.chat_spent_micros(store.today())
    state = ("Включён до " + moscow(until) + ". Пиши обычным текстом."
             if until else "Выключен. Для согласия напиши /ai on.")
    return ("DeepSeek Flash · " + state +
            "\nПробный срок 30 дней без автопродления. Расчётные пределы $0,10 в сутки UTC и $1 за срок. "
            f"С учётом резервов осталось на сегодня ${max(0,min(100000-daily,1000000-total))/1e6:.4f}, "
            f"на срок ${max(0,1000000-total)/1e6:.4f}. Это лимиты Skynet.\n"
            "DeepSeek получит твой вопрос, до трёх предыдущих пар реплик и сводку плана, целей и числа задач и заявок. По вопросам о системе доступны структура и фрагменты кода без комментариев и литералов, статистика работы. "
            "Не присылай секреты. Остановить — /ai off.")


def _route_key(owner, category):
    return f"dialogue-route:v1:{owner}:{category}"


def _route(store, key):
    with store._db_lock:
        row = store.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else {"errors":0,"remaining":0,"recoveries":0}


def _observe(store, key, native, leaked):
    """Back off malformed tool output for this owner and task only. Never retry a paid call."""
    with store._db_lock, store.db:
        store.db.execute("BEGIN IMMEDIATE")
        data = _route(store,key)
        if native != (data["remaining"]==0):
            return
        if native:
            data["errors"] = data["errors"]+1 if leaked else 0
            if data["errors"]>=2:
                data.update(errors=0,remaining=3)
                logging.getLogger("skynet").info("Dialogue switched to preloaded evidence")
        else:
            data["remaining"] = 0 if leaked else data["remaining"]-1
            data["recoveries"] += int(not leaked)
        store.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                         (key,json.dumps(data)))


def ask(store, settings, job):
    owner, payload = job["owner_telegram_user_id"], job["payload"]
    if (not ready(settings) or owner not in settings.telegram_allowed_user_ids
            or payload.get("telegram_chat_id") != owner or payload.get("telegram_user_id") != owner
            or not store.chat_access(owner)):
        raise RuntimeError("Private chat disabled")
    question = payload["text"]
    if not question.strip() or len(question) > 4000 or SECRET.search(question) or CONTACT.search(question):
        raise ValueError("Invalid private question")
    messages = [{"role":"system", "content":context(store,owner)}]
    task = payload.get("owner_task")
    data = owner_plan.current()
    if task and (not data or getattr(data, "cached", False)):
        return "Нет актуального плана для разбора. Дождись обновления /agenda и повтори поручение."
    snapshot = mission.plan_snapshot(data)
    version, plan = snapshot
    if not task and mission.identity_question(question):
        if store.is_paused():
            raise RuntimeError("Private chat disabled")
        return mission.introduction(plan)
    messages[0]["content"] += "\n" + "\n".join(plan)
    if task in ("срочно","обычно","позже"):
        messages[0]["content"] += ("\nПоручение владельца. Приоритет — "+task+
            ". Если без критического решения владельца нельзя продолжить, начни с [OWNER_DECISION] и задай один вопрос в формате Вопрос? | Вариант А | Вариант Б. Каждый вариант до 50 символов. Без запросов пароля или согласования платежа. Иначе предложи цель, последовательность действий и проверяемый результат. Укажи зависимость или риск. Не выдавай предложение за выполненное действие. Согласование отдельное.")
    from .director_core import code_question
    query = code_question(" ".join(question.casefold().replace("ё","е").strip(" «»?!.,").split()))
    technical = query is not None or re.search(r"\.py\b|github|гитхаб|railway|своем коде|твой код|работает код|сво[йюего]+ код|исходник|модул[ьяеи]",question,re.I)
    from . import workshop
    from .release import runtime
    facts = runtime(store)+"\n"+workshop.status(store,owner)
    if re.search(r"заказ|поиск|наш[её]л|продаж|клиент|проект|доход|зарабат|что (?:ты )?сделал|как дела|что мешает|план|работа|автоном|интернет|доступ|источник|гитхаб|github",question,re.I):
        from .market import funnel
        facts += "\n"+funnel(store,settings,owner)[:1800]
    if re.search(r"рын[ок]|спрос|агент|иде[ияюй]|зарабат|направлен|прибыл",question,re.I):
        from .ideas import panel
        facts += "\n"+panel(store,settings)
    if re.search(r"умнее|интеллект|обуч|учишься|саморазвит|сво[яюей]+ модел|собственн",question,re.I):
        from .text_lab import panel
        facts += "\n"+panel(store,settings,owner)
    if re.search(r"старш|брат|тупик|ментор|mentor",question,re.I):
        from .engineering import mentor
        from .skill_review import preview
        from .learning import SKILLS
        facts += "\n" + preview(store.learning_snapshot(), SKILLS)
        facts += "\n"+mentor(workshop.state(store,owner).get("engineering",{}))
    messages[0]["content"] += ("\nОтвечай как собеседник. Сначала прямой ответ, затем причина и результат. "
        "Не перечисляй команды без просьбы. Отделяй учебные проверки от работы на реальных данных. "
        "Вопрос сам по себе не меняет состояние. Новые факты важнее старой переписки.\n"+facts)
    for turn in () if technical else store.recent_owner_dialogue(owner, job["id"], kind="deepseek_chat"):
        history = turn["user"] + " " + turn["assistant"]
        if not mission.obsolete(turn["assistant"]) and not SECRET.search(history) and not CONTACT.search(history) and not protocol_leak(history):
            messages.extend([{"role":"user","content":turn["user"]},
                             {"role":"assistant","content":turn["assistant"]}])
    messages.append({"role":"user","content":question})
    fallback = ""
    if technical:
        match = re.search(r"(?<![a-z0-9_])([a-z][a-z0-9_]{0,63}\.py)\b",question,re.I)
        arg = match[1].lower() if match else "files"
        from .director_core import code_panel
        evidence = code_panel(settings,owner,arg)
        if not match:
            from .director_core import capability_reply
            capability = capability_reply(store,settings,owner,question.casefold().rstrip("?! ."))
            if capability:
                evidence += "\n"+capability
        if match:
            from .director_core import read_file, installed_modules, module_outline
            path = installed_modules().get(arg)
            if path:
                try:
                    symbols = module_outline(path)
                    if arg=="agent.py" and re.search(r"\brun_job\b",question,re.I):
                        from .director_core import dispatch_map
                        evidence = "\n".join(evidence.splitlines()[:2])+"\n"+dispatch_map(path)
                    point = next((v for k,v in sorted(symbols.items(),key=lambda pair:-len(pair[0])) if re.search(
                        r"(?<!\w)"+re.escape(k.split(".")[-1])+r"(?!\w)",question,re.I)),1)
                    evidence += "\n"+read_file(arg,point,point+19)
                except (OSError,ValueError,SyntaxError,RecursionError):
                    pass
        logging.getLogger("skynet").info("Code route grounded module=%s",bool(match))
        messages[0]["content"] += "\nУже проверено локально, данные установленной версии —\n"+evidence
        fallback = "Ответ модели недоступен. Проверено на сервере\n"+evidence
    from . import source_audit
    receipts = {}
    if source_audit.requested(question):
        receipts["audit_sources"] = source_audit.run(store, settings, owner)
        messages[0]["content"] += "\nРезультат audit_sources уже получен. Объясни кратко, без повтора таблицы.\n" + receipts["audit_sources"]

    def with_receipt(reply, header=""):
        # Preserve the complete analysis and the local approval instructions.
        # Shorten long diagnostics before joining the parts.
        if not receipts:
            return header + reply
        prefix = header + f"Сервер · задача #{job['id']}\n"
        room = 12000 - len(prefix) - len(reply) - 2
        audit = receipts["audit_sources"]
        if len(audit) > room:
            marker = "… [диагностика сокращена]"
            if room < len(marker):
                return (header + reply)[:12000]
            audit = audit[:room-len(marker)] + marker
        return prefix + audit + "\n\n" + reply

    key = _route_key(owner,"code" if technical else "chat")
    native = _route(store,key)["remaining"]==0
    if not native:
        messages[0]["content"] += "\nИспользуй только предоставленные факты. Если сведений мало, прямо скажи об этом."
    try:
        answer = _dialogue(store,settings,owner,job["id"],messages,native,receipts)
        leak = protocol_leak(answer)
        _observe(store,key,native,leak)
        latest = mission.plan_snapshot(owner_plan.current())
        if snapshot != latest:
            _, current_facts = latest
            return "План изменился во время ответа. Предыдущий разбор отменён.\n" + "\n".join(current_facts)
        from .reply_review import check
        checked=check(store,owner,answer)
        if leak:
            return with_receipt(fallback or checked)
        if checked!=answer:
            return checked
        if task in ("срочно","обычно","позже") and answer.strip():
            if answer.lstrip().startswith("[OWNER_DECISION]"):
                from .owner_cycle import put
                query = answer.lstrip()[len("[OWNER_DECISION]"):].strip()[:2500]
                if not query or SECRET.search(query) or CONTACT.search(query):
                    query = "Какой вариант решения выбрать? Уточни задачу без секретов и контактов."
                from .reply_review import format_question
                query=format_question(query)
                sent = put(store, "deepseek-"+str(job["id"]), "question",
                           "Разбор поручения № "+str(job["id"]), query, "DeepSeek")
                return owner_plan.ReviewedTask("Разбор приостановлен. "+("Подробности в очереди карты." if sent else
                        "Карта недоступна.")+"\n"+query[:1400]+
                        "\nВыбери кнопкой. Выбор сохраняется локально и ничего не разрешает.", version)
        if technical:
            if re.search(r"не (?:вижу|читаю|получаю|имею доступа)|нет доступа к (?:своему )?коду|не могу (?:читать|открыть|видеть)",answer,re.I):
                return with_receipt("Сверка с установленной версией\n"+evidence)
            label = "список модулей" if arg=="files" else arg
            answer += "\n\nПроверено на сервере · "+label+"\n"+"\n".join(evidence.splitlines()[:2])
        if task in ("срочно","обычно","позже") and answer.strip():
            header = (f"Разбор поручения #{job['id']} · {task}\n"
                      f"Чтобы добавить в приватный план GitHub, отправь /approve {job['id']} краткое название. "
                      "В план попадут название, приоритет и служебные поля.\n\n")
            return owner_plan.ReviewedTask(with_receipt(answer, header), version)
        return with_receipt(answer)
    except RuntimeError:
        if (fallback or receipts) and store.chat_access(owner) and not store.is_paused():
            return with_receipt(fallback or "Пояснение модели недоступно.")
        raise


def _schema(name,description,properties):
    return {"type":"function","function":{"name":name,"description":description,
            "parameters":{"type":"object","properties":properties,"required":list(properties),
                          "additionalProperties":False}}}


TOOLS = [
    _schema("list_files","Список установленных модулей Skynet и версия",{}),
    _schema("module_outline","Классы, функции и номера строк установленного модуля, без текста исходника",
            {"filename":{"type":"string","description":"Имя модуля, например agent.py"}}),
    _schema("read_file","До 40 строк из установленного модуля, без литералов и комментариев",
            {"file_path":{"type":"string"},"start_line":{"type":"integer"},"end_line":{"type":"integer"}}),
    _schema("audit_sources","Проверить снимки лент разовых заказов и запустить местные тесты чтения без сети",{}),
    _schema("work_status","Состояние работы, продукта, задач и поиска за 24 часа",{}),
]


def _tool(store,settings,owner,name,args,receipts):
    from .director_core import code_panel
    if name=="list_files" and args=={}:
        return code_panel(settings,owner,"files")
    if (name=="module_outline" and isinstance(args,dict) and set(args)=={"filename"}
            and isinstance(args["filename"],str) and re.fullmatch(r"[a-z][a-z0-9_]{0,63}\.py",args["filename"])):
        return code_panel(settings,owner,args["filename"])
    if name=="read_file" and isinstance(args,dict) and set(args)=={"file_path","start_line","end_line"}:
        from .director_core import read_file
        return read_file(**args)
    if name=="audit_sources" and args=={}:
        from .source_audit import run
        if name not in receipts:
            receipts[name] = run(store, settings, owner)
        return receipts[name]
    if name=="work_status" and args=={}:
        from . import market, workshop, release
        funnel = market.funnel(store,settings,owner)
        return (release.runtime(store)+"\n"+workshop.status(store,owner)+"\n"+funnel
                +"\nСчётчики очереди "+json.dumps(store.status()["jobs"]))
    return "Запрос отклонён. Инструмент или параметры недоступны."


def _dialogue(store,settings,owner,jid,messages,native,receipts):
    choice = _request(store,settings,owner,jid,messages,native)
    msg = choice["message"]
    logging.getLogger("skynet").info("Private tools selected=%s",choice.get("finish_reason")=="tool_calls")
    if choice.get("finish_reason")=="tool_calls":
        if not native:
            raise RuntimeError("Tools disabled for this round")
        calls = msg.get("tool_calls")
        if not isinstance(calls,list) or not 1<=len(calls)<=3:
            raise RuntimeError("Invalid tool count")
        results,seen,validated = [],set(),[]
        for call in calls:
            if not isinstance(call,dict) or call.get("type")!="function":
                raise RuntimeError("Invalid tool type")
            key,fn = call.get("id"),call.get("function")
            if (not isinstance(key,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}",key)
                    or key in seen or not isinstance(fn,dict)):
                raise RuntimeError("Invalid tool id")
            name,raw = fn.get("name"),fn.get("arguments")
            if (not isinstance(name,str) or name not in {t["function"]["name"] for t in TOOLS}
                    or not isinstance(raw,str) or len(raw)>256):
                raise RuntimeError("Unknown tool")
            if store.is_paused() or not store.chat_access(owner):
                raise RuntimeError("Private chat disabled")
            seen.add(key)
            validated.append({"id":key,"type":"function","function":{"name":name,"arguments":raw}})
            try:
                args = json.loads(raw)
            except ValueError:
                args = None
            result = _tool(store,settings,owner,name,args,receipts)
            results.append({"role":"tool","tool_call_id":key,"content":result[:3000]})
        messages.append({"role":"assistant","content":None,"tool_calls":validated})
        messages.extend(results)
        logging.getLogger("skynet").info("Private tools results=%d",len(results))
        choice = _request(store,settings,owner,f"{jid}:tools",messages,False)
        msg = choice["message"]
    answer = msg.get("content")
    # A partial web response is advisory only. Never accept it as a tool call or task review.
    partial = (str(jid).startswith("web:") and not native and choice.get("finish_reason")=="length")
    if (not (partial or choice.get("finish_reason")=="stop") or msg.get("tool_calls")
            or not isinstance(answer,str) or not answer.strip() or len(answer)>11000 or SECRET.search(answer)):
        raise RuntimeError("Invalid final answer")
    if store.is_paused() or not store.chat_access(owner):
        raise RuntimeError("Private chat disabled")
    if partial:
        receipts["partial"] = True
    return answer.strip()


def _request(store,settings,owner,reservation,messages,tools):
    body = json.dumps({"model":MODEL, "thinking":{"type":"disabled"}, "stream":False,
                       "max_tokens":1600, "messages":messages, **({"tools":TOOLS} if tools else {})}, ensure_ascii=False).encode()
    # Peak USD rates per million. Reserve for each input byte plus framing and maximum output.
    micros = ((len(body)+1024)*3+9)//10 + 1920
    if not store.reserve_direct_chat(owner, reservation, micros):
        raise RuntimeError("Private chat limit or access")
    conn = http.client.HTTPSConnection("api.deepseek.com", timeout=60)
    try:
        conn.request("POST","/chat/completions",body,{"Content-Type":"application/json",
                     "Authorization":"Bearer "+settings.deepseek_key})
        response = conn.getresponse()
        from .development import observe_access
        observe_access(store,settings,"deepseek",response.status)
        if response.status != 200:
            raise RuntimeError("DeepSeek HTTP " + str(response.status))
        raw = response.read(131073)
        if len(raw) > 131072:
            raise ValueError
        reply = json.loads(raw)
        choice, = reply["choices"]
        msg = choice["message"]
        if not isinstance(msg,dict) or msg.get("role")!="assistant" or msg.get("function_call"):
            raise ValueError
        usage = reply.get("usage")
        if isinstance(usage, dict):
            n_in, n_out = usage.get("prompt_tokens"), usage.get("completion_tokens")
            if (type(n_in) is int and 0 < n_in <= len(body)+1024
                    and type(n_out) is int and 0 < n_out <= 1600):
                store.settle_chat(reservation, n_in, n_out)
        return choice
    except TimeoutError:
        raise RuntimeError("DeepSeek timeout") from None
    except (KeyError, ValueError, TypeError, RecursionError, OSError, http.client.HTTPException):
        raise RuntimeError("DeepSeek response unavailable") from None
    finally:
        conn.close()
