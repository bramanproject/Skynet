"""Opt-in API evaluation with a fixed synthetic prompt, no owner input or tool calls."""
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
        if factory is None:
            if provider == "openai":
                from openai import OpenAI as factory
            else:
                from google.genai import Client as factory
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
        if provider == "openai":
            with factory(api_key=key, base_url="https://api.openai.com/v1",
                         max_retries=0, timeout=60) as client:
                response = client.responses.create(model=model, input=prompt(), store=False,
                                                   max_output_tokens=2048)
        else:
            with factory(api_key=key, vertexai=False, http_options={
                "base_url":"https://generativelanguage.googleapis.com",
                "timeout":60000, "retry_options":{"attempts":1}}) as client:
                response = client.interactions.create(model=model, input=prompt(), store=False)
        if response.status != "completed":
            return {"status":"incomplete"}
        return {"status":"scored","requested_model":model, **parse(response.output_text)}
    except Exception:
        return {"status":"unverified"}


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1] if len(sys.argv)==2 else "", os.environ)))
