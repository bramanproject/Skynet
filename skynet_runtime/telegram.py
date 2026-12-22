import re
import json
import hashlib
from decimal import Decimal
import logging
import time
import urllib.parse
import urllib.request
from .owner_control import OwnerControl

log = logging.getLogger(__name__)
MAX_OWNER_MESSAGE_CHARS = 12000


# Exact local shortcuts. Questions use private dialogue when enabled.
_LOCAL = {
    "поставь на паузу": "/pause", "приостанови работу": "/pause",
    "возобнови работу": "/resume", "сними паузу": "/resume",
    "покажи очередь": "/tasks", "покажи задачи": "/tasks",
    "как работает сотрудник": "/desk",
    "как ты зарабатываешь": "/sales", "что с продажами": "/sales", "продажи": "/sales",
    "покажи предложения клиентам": "/sales", "примеры услуг": "/sales demo",
    "почему нет заказов": "/screening", "как идет поиск": "/screening", "почему нет клиентов": "/screening",
    "лаборатория": "/lab", "как ты учишься": "/lab", "результаты обучения": "/lab",
    "чему ты научился": "/learn", "чему научился": "/learn", "как идет обучение": "/learn",
    "что мешает": "/access", "проблемы доступа": "/access",
    "что нашел": "/work", "новые заказы": "/work", "что нашел по заказам": "/work",
    "есть новые заказы": "/work", "есть ли новые заказы": "/work",
    "нашел заказы": "/work", "что ты нашел по заказам": "/work", "есть заказы": "/work",
    "покажи новые заказы": "/work", "какие заказы нашел": "/work",
    "проверка счета": "/invoice", "покажи проверку счета": "/invoice",
    "качество ответов": "/quality", "память": "/memory",
    "все направления": "/ops", "отчет по всем направлениям": "/ops",
    "что сейчас работает": "/ops", "как продвигается скайнет": "/ops",
    "что с гемини": "/ops", "что с gemini": "/ops",
    "как дела у компании": "/overview", "как дела у скайнета": "/overview",
    "отчет инвестору": "/overview", "что у нас": "/overview",
    "тренды": "/radar", "каналы": "/media",
    "дневник": "/diary", "результаты канала": "/funnel",
    "покажи пост": "/post", "проверь канал": "/channel",
    "что с сервером": "/status", "как работает скайнет": "/status",
    "как дела": "/status", "статус": "/status",
    "задачи": "/tasks", "покажи мои задачи": "/tasks", "что в очереди": "/tasks",
    "покажи заказы": "/inbox", "мои заказы": "/inbox", "заказы": "/inbox",
    "что с источниками": "/sources", "источники": "/sources",
    "сколько заработали": "/finance RUB", "финансы": "/finance RUB",
    "подходящие заказы": "/demand", "что подходит": "/demand",
    "инструменты": "/tools", "находки": "/tools",
    "план": "/plan", "что делать дальше": "/plan", "какой план": "/plan",
    "прогресс": "/progress", "что в работе": "/progress",
    "отчет": "/progress", "что готово": "/progress",
    "сводка": "/brief", "что сделано": "/brief", "что ты сделал": "/brief",
    "меню": "/panel", "помощь": "/panel",
}


class TelegramBot:
    def __init__(self, settings, store):
        self.s = settings
        self.store = store
        self.bot_key = hashlib.sha256(settings.telegram_bot_token.encode()).hexdigest() if settings.telegram_bot_token else 'disabled'
        self.offset = store.telegram_offset(self.bot_key)
        self.owner_control = OwnerControl(store, settings.telegram_allowed_user_ids)

    def _api(self, method, payload=None, timeout=40):
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{self.s.telegram_bot_token}/{method}",
            data=urllib.parse.urlencode(payload or {}).encode(),
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read(2 * 1024 * 1024 + 1)
            if len(raw) > 2 * 1024 * 1024:
                raise RuntimeError("Telegram response exceeds 2 MiB")
            result = json.loads(raw.decode("utf-8"))
        if not isinstance(result, dict) or result.get("ok") is not True or "result" not in result:
            raise RuntimeError("Invalid or unsuccessful Telegram response")
        data = result["result"]
        if method == "getUpdates" and (not isinstance(data, list) or len(data)>20):
            raise RuntimeError("Invalid Telegram update batch")
        if method == "sendMessage" and not isinstance(data, dict):
            raise RuntimeError("Invalid Telegram send result")
        return data

    def send(self, chat_id, text, *, review_job=None):
        from . import reply_review
        text=reply_review.check(self.store,chat_id,str(text))
        for i in range(0,len(text),1800):
            payload={"chat_id":chat_id,"text":text[i:i+1800],"disable_web_page_preview":"true"}
            if review_job and i+1800>=len(text):
                payload["reply_markup"]=reply_review.keyboard(self.store,chat_id,review_job,text)
            self._api("sendMessage",payload)

    def _product(self, owner, *, desk=False, office=False):
        from .workshop import product
        if owner not in self.s.telegram_allowed_user_ids:
            return
        try:
            from .workshop import desktop
            if office:
                from .office import snapshot
                payload = snapshot(self.store,self.s)
                filename = "Skynet-Office.html"
            else:
                payload = desktop(self.store,self.s,owner) if desk else product(self.store,owner)
                filename = "Skynet-Desk.html" if desk else "Linevia.html"
            if payload is None:
                self.send(owner,"Нет актуальной сборки. Напиши «Строй Скайнет».")
                return
            boundary = "skynet"+hashlib.sha256(payload).hexdigest()
            body = (f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{owner}\r\n'
                    f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{filename}"\r\n'
                    'Content-Type: text/html; charset=utf-8\r\n\r\n').encode()+payload+f"\r\n--{boundary}--\r\n".encode()
            req = urllib.request.Request(f"https://api.telegram.org/bot{self.s.telegram_bot_token}/sendDocument",
                     data=body,headers={"Content-Type":"multipart/form-data; boundary="+boundary})
            with urllib.request.urlopen(req,timeout=30) as response:
                if json.loads(response.read(65536)).get("ok") is not True:
                    raise ValueError
        except (OSError,ValueError,RuntimeError,AttributeError):
            self.send(owner,"Не удалось подтвердить доставку файла. Проверь чат перед повтором.")

    def _enqueue_owner_text(self, chat_id, user_id, message_id, text):
        job_id = self.owner_control.submit_message(
            user_id, text[:MAX_OWNER_MESSAGE_CHARS], channel="telegram",
            request_id=str(message_id), telegram_chat_id=chat_id,
        )
        self.store.event("info", "owner_message_queued", {
            "job_id": job_id,
            "telegram_user_id": user_id,
            "telegram_chat_id": chat_id,
            "telegram_message_id": message_id,
        })
        self.send(chat_id, f"Понял. Передал запрос управляющему ИИ Skynet. Задача #{job_id} поставлена в очередь.")
        return job_id

    def _handle(self, update):
        if "callback_query" in update:
            from .reply_review import handle
            return handle(self,update["callback_query"])
        msg = update.get("message")
        if not isinstance(msg, dict):
            return
        chat, sender = msg.get("chat"), msg.get("from")
        if not isinstance(chat, dict) or not isinstance(sender, dict):
            return
        chat_id = chat.get("id")
        user_id = sender.get("id")
        message_id = msg.get("message_id")
        raw_text = msg.get("text", "")
        if not isinstance(raw_text, str):
            return
        text = raw_text.strip()

        if type(chat_id) is not int or type(user_id) is not int or type(message_id) is not int or message_id <= 0:
            return
        # No replies in public spaces and no commands from bots or on behalf of other chats.
        if (chat.get("type") != "private" or chat_id != user_id or not 0 < user_id < 2**52
                or sender.get("is_bot") or "sender_chat" in msg or "via_bot" in msg):
            return
        if not self.s.telegram_allowed_user_ids:
            if (self.s.telegram_bot_token and text in ("/id", "/start")
                    and "forward_origin" not in msg and "forward_date" not in msg):
                self.send(chat_id, f"Ваш Telegram ID\n{user_id}\nДоступ к управлению закрыт.")
            return
        if user_id not in self.s.telegram_allowed_user_ids:
            return
        if "forward_origin" in msg or "forward_date" in msg:
            from .demand import forwarded_order
            body = text or msg.get("caption", "")
            entities = msg.get("entities" if text else "caption_entities", [])
            if isinstance(body, str):
                self.send(chat_id, forwarded_order(self.store, user_id, body, entities))
            return
        if not text:
            if msg.get("voice") or msg.get("audio"):
                self.send(chat_id, "Голосовые сообщения пока не подключены. Сейчас можно написать команду обычным текстом.")
            return

        if text.split(None,1)[0].casefold()=="/memory" and len(text.split(None,1))==2:
            from .project_memory import handle as project_notes
            self.send(user_id, project_notes(self.store,user_id,text.split(None,1)[1],message_id))
            return
        if text.split(None,1)[0].casefold().split("@")[0]=="/compare":
            from .export_check import report
            parts = text.split(None,1)
            self.send(user_id, report(parts[1] if len(parts)==2 else ""))
            return
        if text.casefold() == "/sources week":
            from .source_history import panel
            self.send(user_id, panel(self.store, self.s))
            return
        if text.split(None,1)[0].casefold()=="/sync":
            from .sync_review import report
            self.send(user_id,report(text))
            return
        if text.casefold() == "/office":
            self._product(user_id,office=True)
            return
        if text.casefold() in ("/processes","/pr"):
            # Read-only status path, independent of chat model availability.
            from . import processes, reply_review
            self.send(user_id,reply_review.status(self.store,user_id)+"\n"+processes.summary(processes.snapshot(self.store,self.s)))
            return
        from .owner_cycle import telegram as owner_mail
        shortcut = " ".join(text.casefold().replace("ё","е").strip(" .!?,").split())
        decision = None if shortcut in _LOCAL else owner_mail(self.store, self.s, text, message_id)
        if decision is not None:
            self.send(chat_id, decision)
            return
        short = text.split(maxsplit=1)
        from . import workshop, skill_cycle
        header = text.splitlines()[0].strip().casefold()
        fields = [field.strip().strip('"') for field in re.split(r"[;,\t]",header)]
        csv_body = (header=="email;amount" or (not text.startswith("/") and "\n" in text and len(fields)>1 and
                    any(skill_cycle.ALIAS.get(field,field) in ("email","amount") for field in fields)))
        if csv_body or short[0].lower().split("@")[0] == "/csv" or text.casefold() == "проверь таблицу":
            from .crm_worker import process
            body = short[1] if len(short) == 2 and text.startswith("/") else ""
            build = workshop.state(self.store,user_id)
            profile = skill_cycle.active(build.get("skill",{})) if build.get("enabled") and not self.store.is_paused() else 0
            self.send(chat_id, process(text if csv_body else body,profile=profile))
            return
        local_command = short[0].casefold()
        from . import mission
        if local_command == "/mission" or mission.identity_question(text):
            self.send(chat_id, mission.introduction(mission.current_plan().splitlines()))
            return
        from . import owner_tasks, owner_plan
        decision = owner_plan.handle(self.store,self.s,user_id,text)
        if decision is not None:
            self.send(chat_id,decision)
            return
        if (owner_tasks.EXPLICIT.fullmatch(text) or local_command in ("/priority","/ai")
                or text.casefold().strip(" .!") in (*owner_tasks.LEVELS,"отмена")):
            reply = owner_tasks.handle(self.store,self.s,user_id,message_id,text)
            if reply is not None:
                self.send(chat_id,reply)
                return
        arg = short[1] if len(short) == 2 else ""
        from .invoice_worker import HEADER, RU, HELP, process as invoice
        if local_command=="/development":
            from .development import panel
            self.send(user_id,panel(self.store,self.s,user_id))
            return
        if local_command=="/intellect":
            from .text_lab import panel
            self.send(user_id,panel(self.store,self.s,user_id))
            return
        from .direct_chat import ready
        direct = bool(ready(self.s) and self.store.chat_access(user_id))
        from .source_audit import requested as audit_requested
        offline_audit = not direct and audit_requested(text)
        if local_command.split("@")[0]=="/audit" or offline_audit:
            from .source_audit import run
            if self.store.is_paused():
                self.send(user_id,"Проверка на паузе.")
            elif arg and not offline_audit:
                self.send(user_id,"Используй /audit без параметров.")
            else:
                self.send(user_id,run(self.store,self.s,user_id))
            return
        if local_command=="/ideas":
            from .ideas import panel
            self.send(user_id,panel(self.store,self.s))
            return
        if local_command=="/mentor":
            from .engineering import mentor
            from .skill_review import preview
            from .learning import SKILLS
            self.send(user_id,mentor(workshop.state(self.store,user_id).get("engineering",{}))
                      + "\n" + preview(self.store.learning_snapshot(), SKILLS))
            return
        if local_command.split("@")[0]=="/engineering":
            from .engineering import panel
            self.send(user_id,panel(self.store,self.s,user_id,code=arg.strip()=="tests"))
            return
        if local_command.split("@")[0]=="/invoice":
            self.send(chat_id,invoice(arg))
            return
        if any(line.strip().casefold() in (HEADER,RU) for line in text.splitlines()):
            self.send(chat_id,HELP)
            return
        if local_command.startswith("запомни:") or local_command.startswith("запомни,"):
            arg = text[len("запомни:"):].strip()
            local_command = "/decision"
        if local_command in ("/memory", "/goal", "/decision", "/forget", "запомни"):
            from .director_core import memory
            action = "/decision" if local_command.startswith("запомни") else local_command
            self.send(chat_id, memory(self.store, user_id, action, arg, message_id))
            return
        if local_command in ("/bench", "/quality"):
            from .quality import benchmark, quality
            handler = quality if local_command == "/quality" else benchmark
            self.send(chat_id, handler(self.store, user_id, arg))
            return
        if local_command in ("/check", "/models"):
            from .model_choice import check, panel
            self.send(chat_id, check(arg) if local_command == "/check" else panel(self.store, user_id, arg))
            return
        if text == "/exam":
            from pilots.order_exam import prompt
            self.send(chat_id, "Скопируй следующее сообщение в новый чат модели. Вставь ответ сюда целиком. "
                      "Проверка локальная. Без расходов на API со стороны Skynet.")
            self.send(chat_id, prompt())
            return
        if text.startswith(("{", "```json", "```{", "```\n{", "/score ", "/score\n")) or text == "/score":
            from .cloud_exam import manual_score
            self.send(chat_id, manual_score(text[6:] if text.startswith("/score") else text))
            return
        phrase = " ".join(text.casefold().replace("ё", "е").rstrip("?! .").split())
        from . import release
        talk = direct and not text.startswith("/") and not self.store.is_paused()
        from .director_core import capability_reply
        if not text.startswith("/"):
            if (re.fullmatch(r"(?:(?:а |то есть )?(?:ты )?(?:сейчас )?(?:видишь|покажи|перечисли|проверь|сколько|какие|что видишь|видишь что) (?:у тебя |есть )?(?:все )?(?:[0-9]+ )?вет(?:ки|ок|ку)(?: на (?:гитхабе|github))?|(?:а )?(?:сейчас )?(?:ты )?(?:видишь что|что видишь) на (?:гитхабе|github))",phrase)
                    or phrase == "ветки github"):
                self.send(user_id,release.branch_report())
                return
            facts = None if talk else capability_reply(self.store,self.s,user_id,phrase)
            if facts:
                self.send(user_id,facts)
                return
        if "?" not in text and "？" not in text:
            result = release.handle(self.store,self.s,user_id,phrase)
            if result is not None:
                self.send(user_id,result)
                return
        requested = workshop.intent(phrase)
        if requested is not None and ("?" in text or "？" in text):
            if not talk:
                self.send(user_id,workshop.status(self.store,user_id)+"\nЭто вопрос. Состояние не менял.")
                return
            requested = None
        if requested is not None:
            self.send(user_id,workshop.control(self.store,self.s,user_id,message_id,requested))
            return
        if phrase in workshop.REPORT and not talk:
            self.send(user_id,workshop.status(self.store,user_id))
            return
        if phrase in {"пришли рабочий стол","покажи рабочий стол","открой рабочий стол","/desktop"} and "?" not in text:
            self._product(user_id,desk=True)
            return
        if phrase in workshop.DOWNLOAD and "?" not in text:
            self._product(user_id)
            return
        from .director_core import code_panel, code_question
        query = arg if local_command.split("@")[0]=="/code" else code_question(phrase)
        if query is not None and talk:
            query = None
        if query is not None:
            self.send(chat_id,code_panel(self.s,user_id,query))
            return
        shortcut = _LOCAL.get(phrase)
        # Preserve imperative controls and explicit panel requests. Questions cannot mutate state.
        question = "?" in text or "？" in text
        if shortcut in ("/pause","/resume") and question:
            if not talk:
                self.send(user_id,"Это вопрос. Состояние очереди не менял.")
                return
        elif shortcut and (not talk or (not question and
                (len(phrase.split())==1 or phrase.startswith(("покажи ","проверь ","отчет "))
                 or shortcut in ("/pause","/resume","/memory","/finance RUB","/quality")))):
            text = shortcut
        command, _, arg = text.partition(" ")
        command = command.split("@")[0].lower()
        funded = getattr(self.s, "funded_model_ready", True)
        from .direct_chat import control, SECRET, CONTACT
        from .director import estimate
        calculation = estimate(phrase) if phrase.startswith("заказ ") else None
        if calculation:
            self.send(chat_id, calculation)
        elif command == "/desk":
            from .desk_loop import panel
            self.send(chat_id,panel(self.store,self.s,user_id))
        elif command == "/trial":
            from .trial import panel
            self.send(chat_id,panel(self.store,self.s,user_id))
        elif command == "/lab":
            from .skill_lab import panel
            self.send(chat_id, panel(self.store,self.s,user_id))
        elif command in ("/learn", "/access"):
            from .learning import report, access
            handler = report if command == "/learn" else access
            self.send(chat_id, handler(self.store,self.s,user_id))
        elif command == "/invoice":
            self.send(chat_id,invoice(arg))
        elif command == "/sales":
            from .sales import panel
            self.send(chat_id,panel(self.store,self.s,user_id,arg))
        elif command == "/screening":
            from .market import funnel
            self.send(chat_id, funnel(self.store,self.s,user_id))
        elif command == "/work":
            from .market import panel
            self.send(chat_id, panel(self.store, self.s, user_id, arg))
        elif command == "/memory":
            from .director_core import memory
            self.send(chat_id, memory(self.store, user_id, command, "", message_id))
        elif command == "/quality":
            from .quality import quality
            self.send(chat_id, quality(self.store,user_id,""))
        elif command in ("/overview", "/ops"):
            from datetime import datetime, timezone
            from .director import operations, snapshot
            report_fn = operations if command == "/ops" else snapshot
            report = report_fn(self.store, self.s, user_id, datetime.now(timezone.utc))
            self.send(chat_id, report)
            if phrase.startswith("отчет ") and len(self.s.telegram_allowed_user_ids)==1:
                from .owner_cycle import put
                put(self.store,"telegram-"+str(message_id),"report",phrase.capitalize(),report,"Telegram")
        elif command == "/reply":
            from .diary import REPLIES
            self.send(chat_id, "Черновик ответа · не отправлен клиенту\n\n" +
                      REPLIES.get(arg.strip().casefold(), "/reply образец или /reply проверка"))
        elif command == "/diary":
            from .diary import menu
            self.send(chat_id, menu())
        elif command in ("/funnel", "/stats"):
            from .diary import funnel
            self.send(chat_id, funnel(self.store, user_id, arg.strip() if command == "/stats" else None))
        elif command in ("/media", "/radar"):
            from .editorial import directory, radar
            self.send(chat_id, directory() if command == "/media" else radar(self.store, self.s))
        elif command == "/post" and arg.strip() == "meme":
            from .editorial import MEME
            self.send(chat_id, "Архивный пример · 18.12.2026 · без публикации\n\n" + MEME)
        elif command == "/post":
            from .channel import POSTS
            body = POSTS.get(arg.strip() or "crm")
            self.send(chat_id, "Черновик · публикации не было\n\n" + body if body else "Серия — /diary. Ещё доступны /post crm и /post margin.")
        elif command == "/channel":
            from .channel import connection
            self.send(chat_id, connection(self.s.telegram_bot_token))
        elif command == "/gpt":
            from .cloud_exam import control as exam_control
            self.send(chat_id, exam_control(self.store, self.s, user_id, arg.strip()))
        elif short[0].casefold() == "/ai" and len(short) == 2 and short[1].casefold() == "test":
            from .deepseek_exam import submit
            self.send(chat_id, submit(self.store, self.s, user_id, message_id))
        elif short[0].casefold() == "/ai" and len(short) == 2 and short[1].casefold() == "usage":
            from .finance_snapshot import report as usage_report
            self.send(chat_id, usage_report(self.store, self.s, user_id))
        elif short[0].casefold() == "/ai":
            action = short[1].casefold() if len(short) == 2 else ""
            if action not in ("", "on", "off", "balance"):
                self.send(chat_id, "Используй /ai, /ai test, /ai balance, /ai usage, /ai on или /ai off. Ключи сюда не присылай.")
            elif action in ("on", "off"):
                self.send(chat_id, control(self.store, self.s, user_id, action))
            else:
                from .deepseek_exam import live_status
                current = live_status(self.store, self.s, user_id)
                info = control(self.store, self.s, user_id, "")
                self.send(chat_id, current if current and action else (current + "\n" + info).strip())
        elif command == "/id":
            self.send(chat_id, f"Ваш Telegram ID\n{user_id}")
        elif command in ("/start", "/help", "/panel") or (not funded and not direct and text.casefold() == "привет"):
            self.send(chat_id,
                "Skynet · Личный пульт\nДоступ владельца подтверждён.\n\n"
                "Можно написать «что в очереди?», «покажи заказы» или «финансы».\n\n"
                "/lab — эксперименты · /learn — навыки · /access — что мешает доступу\n"
                "/ops — все направления · /overview — как дела у компании?\n"
                "/sales — предложения · /sales crm — общая база · /sales calc — время и затраты\n"
                "/work — заказы · /screening — причины отсева\n"
                "Для расчёта напиши «Заказ 12000, комиссия 15%, расходы 3200»\n"
                "/sync — проверить метки речи и движения\n"
                "/radar — темы RSS · /media — каналы · /post meme — юмор\n"
                "/diary — семь выпусков · /funnel — результаты канала\n"
                "/post crm и /post margin — черновики · /channel — проверка канала\n"
                "/tools — находки с Хабра и Hacker News\n"
                "/mission — цели и план · /memory — память · /goal текст — цель · /decision текст — решение\n"
                "/quality — скорость, расходы и оценки ответов · /bench — задачи для моделей\n"
                "/engineering — диагностика · /desktop — рабочее место · /runtime — сервер · /release — подготовить коммит Linevia\n"
                "Строй Скайнет · Как идёт сборка · Пришли продукт · Останови мастерскую\n"
                "Задача: текст — поручение с выбором срочности · /development — задача разработки · /intellect — обучение модели · /ideas — сигналы спроса · /audit — проверка лент · /mentor — тупики\n"
                "/code — установленный код · /desk — цикл проверки проектов · /trial — фоновый ИИ · /plan — текущий приоритет · /plan saved — последний ежедневный план\n"
                "/invoice help — сверка обезличенной таблицы\n"
                "/csv — проверка CRM · /compare — сверка двух таблиц\n"
                "Перешли текст заказа или напиши /check текст · /models — сравнение\n"
                "/exam — сравнить ответы моделей без API\n"
                "/gpt — проверка готовности GPT-OSS на 20 заявках\n"
                "/ai — DeepSeek · /ai usage — сводка для карты · /ai off — отключить\n"
                "/progress — готово, в работе, в очереди и сбои\n"
                "/brief — сводка за 24 часа · /brief off — отключить вечерние отчёты · /brief on — включить\n"
                "/status — состояние сервера и ИИ\n"
                "/pause — остановить запуск новых задач\n/resume — возобновить\n"
                "/office — свежая панель файлом · /web — вход на карту · /report тема — запрос отчёта\n"
                "/agenda — план владельца · /task текст — разобрать поручение\n"
                "/tasks — задачи · /result 123 — результат · /cancel 123 — отмена\n"
                "/sources — сбор · /sources week — неделя · /demand — карточки\n"
                "/draft 123 — черновик по номеру из /demand\n"
                "/lead и ссылка FL.ru — сохранить заказ · /inbox — пересылки\n"
                "/company — направления · /investments — предложения · /finance RUB — учёт\n"
                "/fetch и ссылка — чтение разрешённой страницы\n"
                + ("DeepSeek включён. Напиши вопрос обычным текстом." if direct else "ИИ настроен. Напиши вопрос или используй /opportunity и ссылку."
                   if funded else "Платный ИИ выключен. Доступны команды пульта."))
        elif command == "/tools":
            from .community import report
            self.send(chat_id, report(self.store, self.s))
        elif command == "/plan":
            from datetime import datetime, timezone
            from .director import review
            if arg.strip() == "saved":
                saved = self.store.latest_review(user_id)
                from .agenda import saved_with_current
                self.send(chat_id, saved_with_current(self.store, saved))
            else:
                from .director_core import priority
                notes = priority(self.store, user_id)
                plan = review(self.store, self.s, user_id, datetime.now(timezone.utc))
                self.send(chat_id, (notes + "\n" + plan).strip())
        elif command == "/progress":
            from .brief import progress
            self.send(chat_id, progress(self.store, self.s, user_id))
        elif command == "/brief":
            from datetime import datetime, timezone
            from .brief import summary
            if arg.strip() in ("on", "off"):
                self.store.set_brief(user_id, arg.strip() == "on")
            elif arg.strip():
                self.send(chat_id, "Используй /brief, /brief off или /brief on.")
                return
            state = ("Вечерняя сводка включена · 20:00 МСК, если есть события."
                     if self.store.brief_enabled(user_id) else "Вечерняя сводка выключена.")
            body = summary(self.store, user_id, datetime.now(timezone.utc)) if not arg.strip() else ""
            if not body and not arg.strip():
                body = "За 24 часа новых пересылок, завершённых задач и проверок источников нет."
            self.send(chat_id, (body + "\n" + state).strip())
        elif command == "/status":
            status = self.store.status()
            jobs = status["jobs"]
            self.send(chat_id,
                "Skynet · Сервер отвечает\n"
                + ("Новые задачи на паузе" if status["paused"] else "Запуск задач разрешён")
                + f"\nВ очереди — {jobs.get('queued',0)} · Выполняются — {jobs.get('running',0)}"
                + ("\nДиалог DeepSeek разрешён · /ai" if direct else "\nИИ настроен" if funded else "\nПлатный ИИ выключен")
                + f"\nВызовы модели сегодня (UTC) — {status['calls_today']}"
                + "\nАвтопубликации выключены.")
        elif direct and not text.startswith("/"):
            if self.store.is_paused():
                self.send(chat_id, "Пауза. Вопрос не отправлен. Для запуска — /resume.")
                return
            if len(text) > 4000 or SECRET.search(text):
                self.send(chat_id, "Вопрос не отправлен. Убери ключи и пароли, оставь до 4000 символов.")
                return
            if CONTACT.search(text):
                self.send(chat_id, "Убери телефон или почту из вопроса. Для местной проверки заказа используй /check.")
                return
            self.store.enqueue("deepseek_chat", {"telegram_chat_id":chat_id,
                "telegram_user_id":user_id, "text":text}, lane="core", priority=10,
                idempotency_key=f"telegram:{chat_id}:{message_id}")
        elif not funded and (command in ("/run", "/opportunity") or not text.startswith("/")):
            self.send(chat_id, "Платный ИИ выключен. Запрос не сохранён в очередь. Открой /ai для диалога или /panel для команд.")
        elif command == "/lead":
            from .demand import import_notice
            self.send(chat_id, import_notice(self.store, user_id, arg, msg.get("entities", [])))
        elif command == "/inbox":
            from .demand import inbox
            self.send(chat_id, inbox(self.store, user_id))
        elif command == "/draft":
            from .demand import draft_for
            self.send(chat_id, draft_for(self.store, self.s, arg.strip()))
        elif command == "/demand":
            from .demand import report
            self.send(chat_id, report(self.store, self.s))
        elif command == "/sources":
            report = self.store.source_report()
            states = {"queued": "в очереди", "running": "в работе", "done": "задача завершена",
                      "failed": "ошибка", "dead_letter": "остановлена после сбоя", "cancelled": "отменена"}
            self.send(chat_id, f"Источники за {report['day']} UTC\n"
                      f"Активных в реестре — {report['active']}. Попыток — {report['attempts']}.\n"
                      f"Сохранено — {report['ok']}. Ошибок — {report['failed']}.\n"
                      f"Сводка по новым данным — {states.get(report['digest'], 'нет задачи')}.")
        elif command == "/company":
            data = self.store.company_overview()
            lines = ["Skynet — состояние компании (внутренний учёт)"]
            for key, title in (("workstreams", "Направления"), ("jobs", "Задачи"), ("investments", "Инвестиции")):
                lines.append(title + ":")
                if not data[key]:
                    lines.append("Нет записей")
                for row in data[key]:
                    name = row.get("portfolio") or row.get("lane") or ""
                    lines.append(f"{name} {row['status']}: {row['count']}".strip())
            self.send(chat_id, "\n".join(lines))
        elif command == "/investments":
            proposals = self.store.list_investment_proposals(limit=10)
            lines = ["Последние инвестиционные предложения (без права расходовать средства)"]
            if not proposals:
                lines.append("Нет предложений.")
            for p in proposals:
                lines.append(f"#{p['id']} {p['title']} | {p['status']}\n"
                             f"Разовые затраты: {p['one_time_cost_minor']} мин. ед. {p['currency']}; "
                             f"повторяющиеся: {p['recurring_cost_minor']} мин. ед. {p['currency']}\n"
                             f"Критерий: {p['success_criteria'][:300]}\n"
                             f"Остановка: {p['stop_conditions'][:300]}")
            self.send(chat_id, "\n\n".join(lines))
        elif command == "/finance":
            currency = (arg.strip() or "USD").upper()
            if currency not in {"USD", "RUB", "EUR"}:
                self.send(chat_id, "Доступные валюты отчёта: USD, RUB, EUR.")
                return
            data = self.store.financial_summary(currency)
            def amount(key):
                return f"{Decimal(data[key]) / Decimal(100):.2f} {currency}"
            self.send(chat_id, "Внутренний финансовый учёт — не банковский баланс.\n"
                      f"Подтверждённые поступления: {amount('confirmed_inflows_minor')}\n"
                      f"Подтверждённые расходы: {amount('confirmed_outflows_minor')}\n"
                      f"Чистый денежный поток: {amount('net_cash_minor')}\n"
                      f"Неподтверждённые записи: {data['pending_entries']}")
        elif command == "/tasks":
            tasks = self.store.list_owner_jobs(user_id, limit=20)
            if not tasks:
                self.send(chat_id, "Пока нет задач, связанных с этим Telegram-аккаунтом.")
            else:
                lines = ["Последние задачи Skynet:"]
                for task in tasks:
                    lines.append(
                        f"#{task['id']} · {task['status']} · {task['lane']} · {task['kind']}"
                    )
                self.send(chat_id, "\n".join(lines))
        elif command == "/result":
            try:
                job_id = int(arg.strip())
                task = self.owner_control.get_result(user_id, job_id)
            except ValueError:
                self.send(chat_id, "Укажи номер задачи: /result 123")
                return
            if task is None:
                self.send(chat_id, "Задача не найдена для этого аккаунта.")
            else:
                detail = task["result"] if task["status"] == "done" else task["error"]
                self.send(chat_id, f"Задача #{job_id}: {task['status']}\n{detail}".strip())
        elif command == "/cancel" and arg:
            try:
                job_id = int(arg.strip())
                if job_id <= 0:
                    raise ValueError("positive id required")
            except ValueError:
                self.send(chat_id, "Укажи номер задачи: /cancel 123")
            else:
                if self.store.cancel_owner_job(job_id, user_id):
                    self.send(chat_id, f"Задача #{job_id} отменена. Отменяются только ещё не начатые задачи.")
                else:
                    self.send(chat_id, "Не удалось отменить задачу: она уже выполняется, завершена или не принадлежит этому аккаунту.")
        elif command == "/pause":
            self.store.set_paused(True)
            self.store.event("warning", "paused_by_owner", {"telegram_user_id": user_id})
            self.send(chat_id, "Пауза включена.")
        elif command == "/resume":
            self.store.set_paused(False)
            self.store.event("info", "resumed_by_owner", {"telegram_user_id": user_id})
            self.send(chat_id, "Работа возобновлена.")
        elif command == "/run" and arg:
            self._enqueue_owner_text(chat_id, user_id, message_id, arg)
        elif command == "/opportunity" and arg:
            url = arg.strip()
            if not url.startswith("https://") or len(url) > 2048:
                self.send(chat_id, "Укажи публичный HTTPS-источник длиной до 2048 символов.")
                return
            job_id = self.store.enqueue("opportunity_review", {
                "url": url, "telegram_user_id": user_id,
                "telegram_chat_id": chat_id, "telegram_message_id": message_id,
                "channel": "telegram",
            }, lane="revenue", priority=50, idempotency_key=f"telegram:{chat_id}:{message_id}")
            self.store.event("info", "commercial_review_queued", {"job_id": job_id, "telegram_user_id": user_id})
            self.send(chat_id, f"Коммерческая оценка #{job_id} поставлена в очередь. Только разрешённые публичные источники; без контактов с клиентами и расходов, кроме лимитированного API.")
        elif command == "/fetch" and arg:
            job_id = self.store.enqueue("fetch_url", {
                "url": arg[:2048],
                "telegram_user_id": user_id,
                "telegram_chat_id": chat_id,
                "telegram_message_id": message_id,
                "channel": "telegram",
            }, lane="research", priority=100, idempotency_key=f"telegram:{chat_id}:{message_id}")
            self.store.event("info", "safe_fetch_queued", {"job_id": job_id, "telegram_user_id": user_id})
            self.send(chat_id, f"Безопасная загрузка #{job_id} поставлена в очередь. Домен должен быть разрешён в SKYNET_FETCH_ALLOWED_HOSTS.")
        elif text.startswith("/"):
            self.send(chat_id, "Неизвестная команда. Используй /help.")
        else:
            self._enqueue_owner_text(chat_id, user_id, message_id, text)

    def poll_once(self):
        from .owner_tasks import expire
        try:
            expire(self.store)
        except Exception as exc:
            log.warning("Draft cleanup failed type=%s",type(exc).__name__)
        self.offset = self.store.telegram_offset(self.bot_key)
        updates = self._api("getUpdates", {"offset": self.offset, "timeout": 25, "limit": 20,
                                           "allowed_updates": json.dumps(["message","callback_query"])}, 35)
        if not isinstance(updates, list) or len(updates)>20 or any(
            not isinstance(u, dict) or type(u.get("update_id")) is not int
            or not 0 <= u["update_id"] < 2**63-1 for u in updates):
            raise RuntimeError("Malformed Telegram update batch")
        for update in sorted(updates, key=lambda u: u["update_id"]):
            update_id = update["update_id"]
            if update_id < self.offset:
                continue
            try:
                self._handle(update)
            except Exception as exc:
                log.warning("Telegram update %s failed: %s", update_id, type(exc).__name__)
                self.offset = self.store.record_telegram_update(self.bot_key, update_id, False)
                if self.offset <= update_id:
                    return False
            else:
                self.offset = self.store.record_telegram_update(self.bot_key, update_id, True)
        return True

    def poll_forever(self):
        if not self.s.telegram_bot_token:
            log.info("Telegram disabled: token missing")
            return
        while True:
            try:
                if not self.poll_once():
                    time.sleep(5)
            except Exception as exc:
                log.warning("Telegram polling failed: %s", type(exc).__name__)
                time.sleep(5)

    def deliver_one(self):
        item = self.store.claim_notification()
        if item is None:
            return False
        if item["recipient"] not in self.s.telegram_allowed_user_ids:
            self.store.settle_notification(item["id"], item["attempts"], permanent=True)
            return True
        try:
            with self.store._db_lock:
                review=self.store.db.execute("""SELECT 1 FROM jobs WHERE id=? AND kind='deepseek_chat'
                    AND status='done' AND owner_telegram_user_id=? AND NOT EXISTS
                    (SELECT 1 FROM notification_outbox WHERE job_id=? AND part>?)""",
                    (item["job_id"],item["recipient"],item["job_id"],item["part"])).fetchone()
            options={"review_job":item["job_id"]} if review else {}
            self.send(item["recipient"], item["message"],**options)
        except Exception as exc:
            log.warning("Telegram delivery %s failed: %s", item["id"], type(exc).__name__)
            self.store.settle_notification(item["id"], item["attempts"])
        else:
            self.store.settle_notification(item["id"], item["attempts"], success=True)
        return True

    def deliver_forever(self, stop_event):
        while not stop_event.is_set():
            try:
                if not self.deliver_one():
                    stop_event.wait(1)
            except Exception as exc:
                log.warning("Telegram outbox failed: %s", type(exc).__name__)
                stop_event.wait(5)
