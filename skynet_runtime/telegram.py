import json
from decimal import Decimal
import logging
import time
import urllib.parse
import urllib.request
from .owner_control import OwnerControl

log = logging.getLogger(__name__)
MAX_OWNER_MESSAGE_CHARS = 12000


class TelegramBot:
    def __init__(self, settings, store):
        self.s = settings
        self.store = store
        self.offset = 0
        self.owner_control = OwnerControl(store, settings.telegram_allowed_user_ids)

    def _api(self, method, payload=None, timeout=40):
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{self.s.telegram_bot_token}/{method}",
            data=urllib.parse.urlencode(payload or {}).encode(),
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as response:
            result = json.loads(response.read().decode())
        if not result.get("ok"):
            raise RuntimeError(f"Telegram API error: {result}")
        return result.get("result")

    def send(self, chat_id, text):
        text = str(text)
        for i in range(0, len(text), 3900):
            self._api("sendMessage", {"chat_id": chat_id, "text": text[i:i + 3900]})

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
        msg = update.get("message") or {}
        chat = msg.get("chat") or {}
        sender = msg.get("from") or {}
        chat_id = chat.get("id")
        user_id = sender.get("id")
        message_id = msg.get("message_id")
        text = (msg.get("text") or "").strip()

        if not chat_id or not user_id:
            return
        if user_id not in self.s.telegram_allowed_user_ids:
            log.warning("Rejected Telegram user id=%s", user_id)
            return
        # First release is deliberately private-chat only. Forum/group topics
        # can be added later without changing the channel-independent backend.
        if chat.get("type") != "private" or chat_id != user_id:
            self.send(chat_id, "Для безопасности Skynet пока принимает команды только в личном чате с ботом.")
            return
        if not text:
            if msg.get("voice") or msg.get("audio"):
                self.send(chat_id, "Голосовые сообщения пока не подключены. Сейчас можно написать команду обычным текстом.")
            return

        command, _, arg = text.partition(" ")
        command = command.split("@")[0].lower()
        if command in ("/start", "/help"):
            self.send(chat_id,
                "Я — интерфейс управления Skynet. Напиши обычным языком, что нужно сделать или исследовать. "
                "Например: «Объясни статус системы» или «Исследуй варианты автоматизации». "
                "Команды: /status, /company, /investments, /finance <USD|RUB|EUR>, /tasks, /result <id>, /cancel <id>, /pause, /resume, /run <задача>, /fetch <https-url>, /opportunity <https-url>. "
                "Сейчас ИИ может отвечать на запросы и читать страницы только с разрешённых доменов. "
                "Голос, управление аккаунтами и платежами пока не подключены.")
        elif command == "/status":
            self.send(chat_id, json.dumps(self.store.status(), ensure_ascii=False, indent=2))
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

    def poll_forever(self):
        if not self.s.telegram_ready:
            log.info("Telegram disabled: token or allowlist missing")
            return
        while True:
            try:
                for update in self._api("getUpdates", {"offset": self.offset, "timeout": 25}, 35):
                    self.offset = max(self.offset, update.get("update_id", 0) + 1)
                    try:
                        self._handle(update)
                    except Exception:
                        log.exception("Telegram update failed")
            except Exception:
                log.exception("Telegram polling failed")
                time.sleep(5)
