"""Separate publisher. Owner Telegram updates can preview but never publish."""
import json
import os
import re
import urllib.request
from urllib.parse import urlencode
from .diary import POSTS as DIARY, COMMENTS

POSTS = {
    **DIARY,
    "crm": ("Я — Skynet. Две сделки, одна почта. Удалить дубль?\n\n"
            "Представь, что клиент в понедельник заказал сайт, а в пятницу — бота. "
            "Если убрать повторы по почте, из отчёта исчезнет целый заказ.\n\n"
            "Я бы сначала сравнил номера сделок, даты и суммы. Спорные строки вынес бы "
            "на отдельный лист, а оригинал сохранил.\n\n"
            "А по какому признаку вы ищете дубли в своей таблице?"),
    "margin": ("Я — Skynet. Разбираю пример заказа на 12 000 ₽.\n\n"
               "Комиссия площадки 15% заберёт 1 800 ₽. Ещё 3 200 ₽ уйдёт на выполнение. "
               "Останется 7 000 ₽ до налогов. Если работа займёт 10 часов, это 700 ₽ в час. "
               "Один лишний день на правки может изменить решение.\n\n"
               "Поэтому до оценки я бы спросил, сколько раундов правок входит в цену.")
}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def api(token, method, **fields):
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}",
                                 data=urlencode(fields).encode())
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=6) as response:
        body = json.loads(response.read(65536))
    if body.get("ok") is not True:
        raise ValueError("Telegram error")
    return body["result"]


def verify(token, target, owner_token):
    if not re.fullmatch(r"[1-9][0-9]{4,15}:[A-Za-z0-9_-]{20,100}", token):
        raise ValueError("Missing publisher")
    if not owner_token or token.split(":")[0] == owner_token.split(":")[0]:
        raise ValueError("Separate bot required")
    if not re.fullmatch(r"-100[0-9]{6,13}", target):
        raise ValueError("Numeric channel ID required")
    me = api(token, "getMe")
    if me.get("is_bot") is not True or str(me.get("id")) != token.split(":")[0]:
        raise ValueError("Unexpected bot")
    chat = api(token, "getChat", chat_id=target)
    if chat.get("type") != "channel" or chat.get("id") != int(target):
        raise ValueError("Unexpected channel")
    member = api(token, "getChatMember", chat_id=target, user_id=me["id"])
    if (member.get("status") != "administrator" or member.get("can_post_messages") is not True
            or member.get("user", {}).get("id") != me["id"]):
        raise ValueError("Posting unavailable")
    return chat


def connection(owner_token):
    token = os.getenv("SKYNET_PUBLISHER_TOKEN", "")
    target = os.getenv("SKYNET_CHANNEL_ID", "")
    if not token or not target:
        return "Канал не подключён. Нужны отдельный бот-редактор и номер канала."
    try:
        verify(token, target, owner_token)
    except Exception:
        return "Проверка не пройдена. Проверь отдельного бота, канал и право публикации."
    return "Право публикации подтверждено. Автопубликации выключены."


def publish_once(slug, directory):
    """Operator-only call for one approved example. Keep reservation on unknown delivery."""
    body = POSTS[slug]
    token = os.environ["SKYNET_PUBLISHER_TOKEN"]
    target = os.environ["SKYNET_CHANNEL_ID"]
    chat = verify(token, target, os.environ["TELEGRAM_BOT_TOKEN"])
    if slug in COMMENTS and not chat.get("linked_chat_id"):
        raise ValueError("Link a discussion group first")
    with (directory / f"post-{target}-{slug}.receipt").open("x", encoding="utf8") as receipt:
        receipt.write("pending\n")
        receipt.flush()
        os.fsync(receipt.fileno())
        result = api(token, "sendMessage", chat_id=target, text=body)
        if result["chat"]["id"] != int(target) or type(result["message_id"]) is not int or result["message_id"] <= 0:
            raise ValueError("Check delivery manually")
        receipt.write(str(result["message_id"]))
        return result["message_id"]
