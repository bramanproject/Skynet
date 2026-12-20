"""Read-only, owner-only summary of confirmed DeepSeek pilot usage."""
import json
import math
import re


def totals(store):
    # A zero-token reservation is a cost ceiling, not a confirmed charge.
    with store._db_lock:
        inputs, outputs, micros, reserved = store.db.execute("""
            SELECT coalesce(sum(CASE WHEN input_tokens+output_tokens>0 THEN input_tokens END),0),
                   coalesce(sum(CASE WHEN input_tokens+output_tokens>0 THEN output_tokens END),0),
                   coalesce(sum(CASE WHEN input_tokens+output_tokens>0
                                     THEN round(estimated_usd*1000000) END),0),
                   count(CASE WHEN input_tokens=0 AND output_tokens=0 THEN 1 END)
            FROM usage WHERE provider='deepseek-pilot'
        """).fetchone()
    if any(type(v) is not int or not 0 <= v < 2**53 for v in (inputs, outputs, reserved)):
        raise ValueError("Bad usage counts")
    if not math.isfinite(micros) or not 0 <= micros <= 10**15:
        raise ValueError("Bad cost estimate")
    return dict(inTokens=inputs, outTokens=outputs, spent=int(micros)/1000000,
                reserved=reserved)


def current_usd(settings):
    from .direct_chat import ready
    from .deepseek_exam import request
    if not ready(settings):
        return None
    response = request(settings.deepseek_key, "/user/balance", timeout=4)
    for entry in response.get("balance_infos", []):
        value = entry.get("total_balance")
        if (entry.get("currency") == "USD" and isinstance(value, str)
                and re.fullmatch(r"[0-9]{1,9}(?:[.][0-9]{1,12})?", value)):
            return float(value)
    return None


def report(store, settings, owner):
    if type(owner) is not int or set(settings.telegram_allowed_user_ids) != {owner}:
        return "Сводка доступна только единственному владельцу."
    if store.is_paused():
        return "Сводка на паузе."
    counts = totals(store)
    try:
        balance = current_usd(settings)
    except Exception:
        # Never forward error bodies, user IDs, credentials or raw provider data.
        balance = None
    return json.dumps(dict(source="skynet-usage-v1", provider="deepseek",
                           period="lifetime", currency="USD", balance=balance,
                           asOf=store.now(), **counts), allow_nan=False, separators=(",", ":"))
