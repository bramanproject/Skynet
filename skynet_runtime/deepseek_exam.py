"""One authorized synthetic exam. No owner text, tools, retries or chat activation."""
import http.client
import json
import logging

from pilots.haiku_check import unique
from pilots.order_exam import compare, prompt
from .direct_chat import MODEL, ready

OUTPUT_LIMIT = 800
CAP_MICROS = 10_000
LABEL = {
    "pending": "Проверка начата. Автоматического повтора нет.",
    "balance": "На момент проверки DeepSeek сообщил о недостаточном балансе.",
    "missing": "Flash не найден в списке моделей.",
    "unverified": "Проверка не завершена. Сверь использование в кабинете.",
    "denied": "Доступ отклонён. Проверь ключ и права проекта.",
    "limited": "Ограничение частоты или квоты.",
    "blocked": "Проверка остановлена до запроса к модели.",
}


class Failure(Exception):
    pass


def request(key, path, body=None):
    connection = http.client.HTTPSConnection("api.deepseek.com", timeout=40)
    try:
        connection.request("GET" if body is None else "POST", path, body,
                           {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status != 200:
            raise Failure({401:"denied", 403:"denied", 402:"balance", 429:"limited"}
                          .get(response.status, "unverified"))
        raw = response.read(131073)
        if len(raw) > 131072:
            raise Failure("unverified")
        return json.loads(raw.decode("utf8"), object_pairs_hook=unique)
    finally:
        connection.close()


def grade(response):
    choice, = response["choices"]
    message = choice["message"]
    raw = message["content"]
    if (choice["finish_reason"] != "stop" or message["role"] != "assistant"
            or message.get("tool_calls") or message.get("function_call")
            or not isinstance(raw, str) or len(raw) > 4096):
        raise Failure("unverified")
    answers = json.loads(raw, object_pairs_hook=unique)
    comparison = compare(answers)
    row = comparison["model"]
    return dict(status="scored", correct=row["correct"], unsafe=len(row["unsafe_drafts"]),
                lost=len(row["missed_suitable"]), failed=row["failed"],
                advance=comparison["next_blind_test"], baseline=comparison["rules"]["correct"])


def check(store, settings, owner, state):
    key = settings.deepseek_key
    balance = request(key, "/user/balance")
    if type(balance.get("is_available")) is not bool:
        raise Failure("unverified")
    state["available"] = balance["is_available"]
    if not state["available"]:
        raise Failure("balance")
    models = request(key, "/models")
    if not any(item["id"] == MODEL for item in models["data"]):
        raise Failure("missing")
    body = json.dumps({"model":MODEL, "messages":[{"role":"user","content":prompt()}],
                       "thinking":{"type":"disabled"}, "stream":False, "temperature":0,
                       "response_format":{"type":"json_object"}, "max_tokens":OUTPUT_LIMIT},
                      ensure_ascii=False).encode()
    # Peak USD / million, uncached. Conservatively count each byte plus framing.
    micros = ((len(body)+1024)*3 + OUTPUT_LIMIT*12 + 9)//10
    if micros > CAP_MICROS or not store.reserve_flash_exam(owner, micros):
        raise Failure("blocked")
    state.update(attempted=True, reserved_micros=micros)
    response = request(key, "/chat/completions", body)
    state.update(grade(response))


def submit(store, settings, owner, message_id):
    if not ready(settings) or owner not in settings.telegram_allowed_user_ids or store.is_paused():
        return "Проверь доступ и паузу через /status и /ai."
    last = store.flash_exam(owner)
    if last and (last.get("status") != "balance" or last.get("attempted") is not False):
        return report(store, owner)
    jid = store.enqueue("flash_exam", {"telegram_user_id":owner, "telegram_chat_id":owner},
                        lane="core", priority=10, idempotency_key=f"telegram:{owner}:{message_id}")
    return f"Проверка №{jid} в очереди. Один тест до $0,01 по расчёту. Результат придёт сюда."


def execute(store, settings, job):
    owner = job["owner_telegram_user_id"]
    if (not ready(settings) or type(owner) is not int or owner not in settings.telegram_allowed_user_ids
            or job["payload"] != {"telegram_user_id":owner, "telegram_chat_id":owner}
            or store.is_paused()):
        raise RuntimeError("Flash exam disabled")
    run_once(store, settings, logging.getLogger("skynet"))
    return report(store, owner)


def run_once(store, settings, log):
    if not ready(settings):
        return
    owner, = settings.telegram_allowed_user_ids
    if not store.begin_flash_exam(owner):
        return
    state = dict(status="unverified", attempted=False)
    try:
        check(store, settings, owner, state)
    except Failure as exc:
        if exc.args and exc.args[0] in LABEL:
            state["status"] = exc.args[0]
    except Exception:
        pass  # Never forward raw provider errors or request contents.
    store.finish_flash_exam(owner, state)
    log.info("Flash exam v1 %s", json.dumps(state, separators=(",",":")))


def report(store, owner):
    row = store.flash_exam(owner)
    if not row:
        return ""
    if row["status"] != "scored":
        note = "DeepSeek Flash · " + LABEL.get(row["status"], LABEL["unverified"])
        if row["status"] == "balance" and row.get("attempted") is False:
            note += (" После пополнения /ai test запустит один тест до $0,01 по расчёту. "
                     "Только 20 вымышленных заказов, без переписки.")
        return note
    return (f"DeepSeek Flash · тест API на 20 учебных заказах. Точно {row['correct']}/20, "
            f"фильтр FL.ru {row['baseline']}/20. Опасных черновиков {row['unsafe']}, "
            f"упущено подходящих {row['lost']}. Ошибки — "
            + (", ".join(map(str, row["failed"])) or "нет")
            + ". Права на действия не менялись.")
