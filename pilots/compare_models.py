"""Opt-in API evaluation with a fixed synthetic prompt, no owner input or tool calls."""
import http.client
import json
import os
import sys
from pathlib import Path

from .order_exam import compare, prompt
from .haiku_check import unique

MODELS = {"openai":"gpt-6.1-terra", "gemini":"gemini-3.8-flash"}


def parse(raw):
    if not isinstance(raw, str) or len(raw) > 4096:
        raise ValueError
    return compare(json.loads(raw, object_pairs_hook=unique))


def _gemini_exam(key, model, connection):
    # A single HTTPS request. No redirect following or automatic retries.
    body = json.dumps({"model": model, "input": prompt(), "store": False,
                       "generation_config": {"max_output_tokens": 2048}})
    client = connection("generativelanguage.googleapis.com", timeout=60)
    try:
        client.request("POST", "/v1beta/interactions", body=body,
                       headers={"Content-Type": "application/json", "x-goog-api-key": key})
        response = client.getresponse()
        if response.status != 200:
            return {"status": {401: "authentication_failed", 403: "access_denied",
                               429: "rate_or_quota_limit"}.get(response.status, "unverified")}
        raw = response.read(65537)
    finally:
        client.close()
    if len(raw) > 65536:
        return {"status": "unverified"}
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    if data.get("status") != "completed":
        return {"status": "incomplete"}
    if data.get("model") != model or data.get("object") != "interaction":
        return {"status": "unverified"}
    steps = data["steps"]
    if (not steps or steps[-1]["type"] != "model_output"
            or any(step["type"] not in ("thought", "user_input") for step in steps[:-1])):
        return {"status": "unverified"}
    parts = steps[-1]["content"]
    if len(parts) != 1 or parts[0]["type"] != "text":
        return {"status": "unverified"}
    return {"status": "scored", "requested_model": model, **parse(parts[0]["text"])}


def run(provider, env, factory=None):
    if provider not in MODELS:
        return {"status":"disabled"}
    prefix = "SKYNET_" + provider.upper()
    key = env.get(prefix + "_TEST_KEY", "").strip()
    billing_flag = "_CAP_VERIFIED" if provider == "openai" else "_UNBILLED_VERIFIED"
    if (not key or env.get(prefix + "_REGION_VERIFIED") != "1"
            or env.get(prefix + billing_flag) != "1"
            or env.get(prefix + "_ORDER_EXAM") != "approved-once"
            or not env.get("SKYNET_EXAM_DIR")):
        return {"status":"disabled"}
    try:
        if factory is None and provider == "openai":
            from openai import OpenAI as factory
    except ImportError:
        return {"status":"sdk_missing"}
    try:
        lockfile = Path(env["SKYNET_EXAM_DIR"]) / ("order-exam-" + provider + "-v1.lock")
        with lockfile.open("x") as lock:
            lock.write("reserved")
            lock.flush()
            os.fsync(lock.fileno())
    except OSError:
        return {"status":"blocked"}
    try:
        model = MODELS[provider]
        if provider == "gemini":
            return _gemini_exam(key, model, factory or http.client.HTTPSConnection)
        with factory(api_key=key, base_url="https://api.openai.com/v1",
                     max_retries=0, timeout=60) as client:
            response = client.responses.create(model=model, input=prompt(), store=False,
                                               max_output_tokens=2048)
        if response.status != "completed":
            return {"status":"incomplete"}
        return {"status":"scored","requested_model":model, **parse(response.output_text)}
    except Exception:
        return {"status":"unverified"}


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1] if len(sys.argv)==2 else "", os.environ)))
