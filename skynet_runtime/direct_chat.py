"""Private text-only DeepSeek pilot, independent of funded background jobs."""
import http.client
import json
import re

MODEL = "deepseek-flash"
SYSTEM = ("Ты Skynet, помощник владельца компании. Отвечай по-русски, конкретно и понятно. "
          "Различай факты, оценки и предложения. У тебя только диалог без инструментов. "
          "Нет доступа к счетам, Telegram, GitHub и серверу. Не утверждай, что выполнил действия. "
          "Не проси пароли или ключи. Для данных сервера предложи /status, /progress или /brief.")
SECRET = re.compile(r"\b(?:sk-[a-zA-Z0-9_-]{16,}|\d{6,13}:[a-zA-Z0-9_-]{25,})|"
                    r"(?:password|пароль|api[_ -]?key|token)\s*[:=]", re.I)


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
    state = ("Включён до " + until[:16].replace("T"," ") + " UTC. Пиши обычным текстом."
             if until else "Выключен. Для согласия напиши /ai on.")
    return ("DeepSeek Flash · " + state +
            "\nПробный срок 30 дней без автопродления. Расчётные пределы $0,15 в сутки UTC и $3 за срок. "
            "DeepSeek получит твой вопрос и до трёх предыдущих пар реплик. "
            "Не присылай секреты. Остановить — /ai off.")


def ask(store, settings, job):
    owner, payload = job["owner_telegram_user_id"], job["payload"]
    if (not ready(settings) or owner not in settings.telegram_allowed_user_ids
            or payload.get("telegram_chat_id") != owner or payload.get("telegram_user_id") != owner
            or not store.chat_access(owner)):
        raise RuntimeError("Private chat disabled")
    question = payload["text"]
    if not question.strip() or len(question) > 4000 or SECRET.search(question):
        raise ValueError("Invalid private question")
    messages = [{"role":"system", "content":SYSTEM}]
    for turn in store.recent_owner_dialogue(owner, job["id"], kind="deepseek_chat"):
        if not SECRET.search(turn["user"] + " " + turn["assistant"]):
            messages.extend([{"role":"user","content":turn["user"]},
                             {"role":"assistant","content":turn["assistant"]}])
    messages.append({"role":"user","content":question})
    body = json.dumps({"model":MODEL, "thinking":{"type":"disabled"}, "stream":False,
                       "max_tokens":1600, "messages":messages}, ensure_ascii=False).encode()
    # Peak USD rates per million. Reserve for each input byte plus framing and maximum output.
    micros = ((len(body)+1024)*3+9)//10 + 1920
    if not store.reserve_direct_chat(owner, job["id"], micros):
        raise RuntimeError("Private chat limit or access")
    conn = http.client.HTTPSConnection("api.deepseek.com", timeout=60)
    try:
        conn.request("POST","/chat/completions",body,{"Content-Type":"application/json",
                     "Authorization":"Bearer "+settings.deepseek_key})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError("DeepSeek HTTP " + str(response.status))
        raw = response.read(131073)
        if len(raw) > 131072:
            raise ValueError
        choice, = json.loads(raw)["choices"]
        msg = choice["message"]
        answer = msg["content"]
        if (choice["finish_reason"] != "stop" or msg["role"] != "assistant" or msg.get("tool_calls")
                or msg.get("function_call") or not isinstance(answer,str) or not answer.strip()
                or len(answer)>11000 or SECRET.search(answer)):
            raise ValueError
        return answer.strip()
    except (KeyError, ValueError, TypeError, RecursionError, OSError, http.client.HTTPException):
        raise RuntimeError("DeepSeek response unavailable") from None
    finally:
        conn.close()
