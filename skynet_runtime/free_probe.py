"""Manual synthetic connectivity check, isolated from Telegram and paid inference."""
import http.client
import json
import os
import re
from decimal import Decimal

from .config import Settings
from .store import Store


def probe(store, env):
    model = env.get("SKYNET_PROBE_MODEL", "")
    provider = env.get("SKYNET_PROBE_PROVIDER", "")
    key = env.get("SKYNET_PROBE_KEY", "")
    if (env.get("SKYNET_PROBE_ENABLED") != "1"
            or not re.fullmatch(r"[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._-]*:free", model)
            or model.startswith("openrouter/")
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", provider)
            or not re.fullmatch(r"[!-~]{1,512}", key)):
        return "disabled"
    if not store.reserve_free_probe():
        return "daily_limit"
    body = {
        "model": model, "max_tokens": 16, "stream": False,
        "messages": [{"role": "user", "content": "Reply with just the digit for 2 + 2."}],
        "provider": {"only": [provider], "allow_fallbacks": False,
                     "data_collection": "deny", "zdr": True,
                     "max_price": {"prompt": 0, "completion": 0, "request": 0}},
    }
    conn = http.client.HTTPSConnection("openrouter.ai", timeout=12)
    try:
        conn.request("POST", "/api/v1/chat/completions", json.dumps(body),
                     {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            return "rejected"
        raw = response.read(65537)
        if len(raw) > 65536:
            return "unverified"
        data = json.loads(raw, parse_float=Decimal)
        cost = data["usage"]["cost"]
        choice, = data["choices"]
        msg = choice["message"]
        if (type(cost) in (int, Decimal) and cost == 0 and data["model"] == model
                and choice["finish_reason"] == "stop" and msg["role"] == "assistant"
                and not msg.get("tool_calls") and not msg.get("function_call")
                and msg["content"].strip() == "4"):
            return "verified_zero_cost_reply"
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError,
            AttributeError, ArithmeticError, RecursionError):
        pass
    finally:
        conn.close()
    return "unverified"


if __name__ == "__main__":
    if os.getenv("SKYNET_PROBE_ENABLED") != "1":
        raise SystemExit("disabled")
    database = Store(Settings.from_env().db_path)
    try:
        result = probe(database, os.environ)
    finally:
        database.close()
    if result != "verified_zero_cost_reply":
        raise SystemExit(result)
    print(result)
