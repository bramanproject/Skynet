"""Owner-only scenario for one fresh opportunity. No booking, dispatch or provider calls."""
from decimal import Decimal, ROUND_HALF_UP
import re

from pilots.opportunity_fit import assess
from . import market, opportunity_book, sales

HELP = ("/sales calc НОМЕР МИНУТЫ ДОСТУПНО ЦЕНА СТАВКА РАСХОДЫ КОМИССИЯ\n"
        "Номер из /sales crm. Время работы и свободное время до срока в минутах. "
        "Цена и прочие расходы в ₽, стоимость часа в ₽, комиссия в процентах.\n"
        "Пример · /sales calc 12 90 120 5000 600 150 10")
UNAVAILABLE = "Карточка недоступна или неоднозначна. Сверь /sales crm."


def _resolve(store, settings, owner, now, number):
    with store._db_lock:
        feeds = {s:store.market_state(s) for s in market.enabled(settings)}
    refs = [(s,f["cards"][number]) for s,f in feeds.items()
            if number in f.get("latest", []) and number in f.get("cards", {})]
    if len(refs) != 1:
        return None
    source, raw = refs[0]
    key = opportunity_book.identity(source,raw.get("url"))
    stamp = market._stamp(now)
    at = raw.get("at")
    if not key or type(at) is not int or not 0 <= stamp-at < market.LIFETIME:
        return None
    ends = raw.get("expires", at+market.LIFETIME)
    if type(ends) is not int or stamp >= ends:
        return None
    for card in opportunity_book.project(feeds,owner,now)["records"]:
        if (card["key"] == key and card["state"] == "candidate"
                and card["sources"].get(source) == "fresh" and raw.get("topics")==[card["topic"]]):
            return card,source


def panel(store,settings,owner,now,args):
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError("Owner required")
    if (len(args)!=7 or not re.fullmatch(r"(?:w?[1-9][0-9]{0,11}|[dchr][0-9]{1,15})",args[0])
            or not all(re.fullmatch(r"[0-9]{1,6}",v) for v in args[1:3])
            or not all(re.fullmatch(r"[0-9]{1,9}(?:[.,][0-9]{1,2})?",v) for v in args[3:])):
        return HELP
    minutes, available = map(int,args[1:3])
    price,hour,extras,rate = (Decimal(v.replace(",",".")) for v in args[3:])
    if not minutes or not price or rate > 100:
        return HELP
    match = _resolve(store,settings,owner,now,args[0])
    if not match:
        return UNAVAILABLE
    card, source = match
    topic = card["topic"]
    try:
        tested = bool(sales.sample(topic))
    except ValueError:
        tested = False
    # No verified bid history in this version. Interest and votes are never outcomes.
    fit = assess(card=card,source=source,required={topic},demonstrated={topic} if tested else set(),
                 minutes=minutes,available=available,history=(),as_of=market._stamp(now))
    if fit["fit"] not in ("feasible","short_time"):
        return "Пример услуги не прошёл проверку. Выполнимость не подтверждена."
    def money(v):
        return v.quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
    labour = money(hour*minutes/60)
    fee = money(price*rate/100)
    cost = labour+fee+extras
    net = price-cost
    margin = ("Запас" if fit["fit"]=="feasible" else "Не хватает")+f" {abs(available-minutes)} мин"
    result = "Убыток" if net < 0 else "Остаток до налогов"
    return (f"Карточка {args[0]} · {topic} · расчёт по твоим данным\n"
            f"Работа {minutes} мин · доступно {available} мин · {margin}.\n"
            "Учебный пример услуги пройден. Требования заказа нужно сверить отдельно.\n"
            f"Цена {price:.2f} ₽ · время {labour:.2f} ₽ · комиссия {fee:.2f} ₽ · прочее {extras:.2f} ₽.\n"
            f"Всего затрат {cost:.2f} ₽. {result} {abs(net):.2f} ₽ при выполнении и полной оплате.\n"
            "Вероятность заказа неизвестна. Подтверждённой истории нет. Без отклика и записи в учёт.")
