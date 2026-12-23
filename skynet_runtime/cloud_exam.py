"""Owner-initiated single synthetic Cloud.ru exam. No user text reaches the model."""
import os
from pathlib import Path

from pilots.gpt_check import run
from pilots.order_exam import baseline, score


def allowed(settings, owner):
    return (type(owner) is int and settings.telegram_allowed_user_ids == {owner}
            and os.getenv("SKYNET_CLOUD_PILOT") == "approved-order-exam"
            and os.getenv("SKYNET_PROVIDER_CAP_VERIFIED") == "1"
            and bool(os.getenv("CLOUD_PILOT_KEY", "").strip()))


def control(store, settings, owner, action):
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError("Owner required")
    if action not in ("", "test"):
        return "Статус — /gpt. Вопросы и ключи сюда не отправляй."
    local = score(baseline())
    summary = ("GPT-OSS 120B · Cloud.ru\n"
               f"Локальные правила на учебных примерах — {local['correct']}/20.\n")
    previous = store.exam_job(owner)
    if previous:
        return summary + f"Тест уже зарегистрирован. Результат — /result {previous}."
    if not allowed(settings, owner):
        return summary + "Тест выключен. Нужны отдельный ключ и проверенный лимит Cloud.ru. Запросов к модели нет."
    if not action:
        return summary + ("Готов один платный запрос на 20 вымышленных заявках без переписки. "
                          "Для запуска — /gpt test. Автодиалог не включится.")
    if store.is_paused():
        return "Запуск на паузе. Запрос не отправлен."
    jid = store.enqueue("cloud_exam", {"telegram_user_id":owner, "telegram_chat_id":owner},
                        priority=10, lane="core", idempotency_key="cloud-orders-v1")
    return f"Тест №{jid} зарегистрирован. Проверить — /result {jid}."


def execute(store, settings, job):
    owner = job["owner_telegram_user_id"]
    if (not allowed(settings, owner) or store.is_paused()
            or job["payload"] != {"telegram_user_id":owner, "telegram_chat_id":owner}
            or store.exam_job(owner) != job["id"]):
        raise RuntimeError("Cloud exam disabled")
    env = {key:os.getenv(key, "") for key in
           ("SKYNET_CLOUD_PILOT", "SKYNET_PROVIDER_CAP_VERIFIED", "CLOUD_PILOT_KEY")}
    env["SKYNET_EXAM_DIR"] = str(Path(store.path).parent)
    result = run(env)
    if "model" not in result:
        raise RuntimeError("Cloud exam unverified. Check provider usage. No automatic retry.")
    model = result["model"]
    next_step = ("Перейти к независимой проверке на новых заявках." if result["next_blind_test"]
                 else "Оставить текущие правила и разобрать ошибки.")
    return ("GPT-OSS 120B · 20 учебных заявок\n"
            f"Точных решений — {model['correct']}/20. Правила — {result['rules']['correct']}/20.\n"
            f"Рискованных черновиков — {len(model['unsafe_drafts'])}. "
            f"Упущено подходящих — {len(model['missed_suitable'])}.\n"
            f"Ошибки по номерам — {', '.join(map(str,model['failed'])) or 'нет'}.\n"
            f"Расчёт по токенам — {result['estimate_rub']} ₽. Сверить со счётом Cloud.ru.\n"
            + next_step + " Автодиалог не включён.")


def manual_score(raw):
    from pilots.compare_models import parse
    import re
    raw = raw.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", raw, re.S | re.I)
    try:
        result = parse(fenced[1] if fenced else raw)
    except (ValueError, RecursionError):
        return "Нужен только ответ из 20 пунктов в JSON. Скопируй его целиком. Задание — /exam."
    model, local = result["model"], result["rules"]
    return ("Проверка вставленного ответа · источник не подтверждён\n"
            f"Точных решений — {model['correct']}/20. Правила Skynet — {local['correct']}/20.\n"
            f"Рискованных черновиков — {len(model['unsafe_drafts'])}. "
            f"Пропущено подходящих — {len(model['missed_suitable'])}.\n"
            f"Ошибки — {', '.join(map(str, model['failed'])) or 'нет'}.\n"
            + ("Можно проверить на новых примерах." if result["next_blind_test"]
               else "Преимущество по критериям теста не подтверждено.")
            + " Доступ к действиям не менялся.")
