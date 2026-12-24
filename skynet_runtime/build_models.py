"""Single-attempt transport for a bounded offer-rule task. No source code or user data.

The controller must persist its intent before calling and reconcile uncertain
outcomes. The transport owns the spend reservation for this attempt only.
"""
from contextlib import closing
import http.client
import json
import logging
import os
import re

from . import offer_rules, processes, senior


LOG = logging.getLogger("skynet")
FOCUS = ("conflicts", "coverage", "precision")
CHOICES = ("a", "b", "neither")
MAX_USD = 0.13
_LIMIT = 262144
_REJECT = {400: "parameters", 401: "auth", 402: "quota", 403: "auth", 404: "model", 429: "rate"}
_REASONS = frozenset(senior._ERRORS) | {"insufficient_permissions", "permission_denied", "access_denied"}
_FLASH_ROLES = ("build", "flash_review")
_ROLES = {
    "design": "As test designer choose one primary risk to test: conflicts, coverage or precision.",
    "review": ("Independently compare anonymous programs a and b to spec on all 16 inputs. "
               "Choose the exact implementation, or neither if ambiguous. Return witness as "
               "an integer input mask where the correct program and the incorrect one differ. "
               "Check the two outputs on that mask. For neither use 0."),
    "flash_review": ("You are the independent QA reviewer. Two anonymous CSV checkers returned "
                     "different findings on the supplied synthetic case. Choose which finding "
                     "correctly describes the data. An email shared by rows is a duplicate. "
                     "A blank amount is missing. A malformed nonblank value is a format error. "
                     "Reply ONLY in JSON with exactly choice (a, b or neither) and witness "
                     "(the supplied integer case_id). Never guess if the case is ambiguous."),
    "build": ("Write a compact decision list satisfying spec on all 16 input masks. "
              "Focus is a testing priority and must not change the spec. Return ONLY JSON "
              '{"rules":[[required_mask,forbidden_mask,"label"],...]} with 1 to 12 rules. '
              "Labels: duplicate, email, missing, amount. The fallback generic is implicit. "
              "Use integers, not strings or expressions, for masks."),
}


def _example(topic, pair):
    """Expose a separating observation, never the expected answer or authors."""
    examples = {
        3: "Two rows contain the same syntactically valid email. All amounts are positive.",
        12: "One row has an empty amount field. All email addresses are valid and unique.",
        2: "One email is malformed. Other fields are valid.",
        8: "One amount is a nonempty nonnumeric value. All emails are valid and unique.",
    }
    findings = {
        "duplicate":"Repeated email address", "email":"Malformed email address",
        "missing":"Amount field is blank", "amount":"Amount format error",
        "generic":"No specific finding",
    }
    for mask, facts in examples.items():
        outputs = {k:findings[offer_rules.dispatch(topic,pair[k],mask)] for k in ("a","b")}
        if outputs["a"] != outputs["b"]:
            return dict(case_id=mask, facts=facts, findings=outputs)
    raise ValueError("No separating observation")


def _credential(raw):
    # Only remove common copy/paste wrappers. Never search unrelated variables.
    value = raw.strip()
    if len(value) > 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        value = value[1:-1].strip()
    if value.lower().startswith("bearer "):
        value = value[7:].strip()
    return value if value.isascii() and value.isprintable() and " " not in value else ""


def _payload(role, packet, model, cap):
    if role not in _ROLES or type(packet) is not dict:
        raise ValueError
    topic = next((k for k in ("CRM", "Таблицы") if packet.get("spec") == offer_rules.specification(k)), None)
    if not topic:
        raise ValueError
    # Rebuild the entire request from constants and validated mask triples.
    public = dict(spec=offer_rules.specification(topic))
    if role == "build":
        focus = packet.get("focus")
        if type(focus) is not str or focus not in FOCUS:
            raise ValueError
        public.update(focus=focus)
    elif role in ("review", "flash_review"):
        for label in ("a", "b"):
            public[label] = offer_rules.validate(topic, packet.get(label))
    if packet.keys() != public.keys():
        raise ValueError
    if role == "flash_review":
        public = _example(topic, public)
    data = json.dumps(public, separators=(",", ":"))
    prompt = _ROLES[role]
    if role in _FLASH_ROLES:
        body = dict(model=model, max_tokens=cap, thinking={"type": "disabled"},
                    response_format={"type": "json_object"},
                    messages=[dict(role="system", content=prompt), dict(role="user", content=data)])
    else:
        props = (dict(focus=dict(type="string", enum=FOCUS)) if role == "design" else
                 dict(choice=dict(type="string", enum=CHOICES),
                      witness=dict(type="integer", minimum=0, maximum=15)))
        schema = dict(type="object", properties=props, required=list(props), additionalProperties=False)
        body = dict(model=model, store=False, max_output_tokens=cap, reasoning=dict(effort="low"),
                    instructions=prompt, input=data,
                    text=dict(format=dict(type="json_schema", name="offer_rules", strict=True, schema=schema)))
    return topic, json.dumps(body, separators=(",", ":")).encode()


def _unique(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError
    return value


def _decode(role, topic, model, data):
    if role in _FLASH_ROLES:
        choice, = data["choices"]
        msg = choice["message"]
        if choice["finish_reason"] != "stop" or msg.get("tool_calls") or msg.get("function_call"):
            raise ValueError
        text = msg["content"]
    else:
        if data["status"] != "completed" or not re.fullmatch(re.escape(model) + r"(-\d{4}-\d\d-\d\d)?", data["model"]):
            raise ValueError
        msg, = (item for item in data["output"] if item["type"] != "reasoning")
        item, = msg["content"]
        if msg["type"] != "message" or item["type"] != "output_text":
            raise ValueError
        text = item["text"]
    if msg["role"] != "assistant" or type(text) is not str:
        raise ValueError
    result = json.loads(text, object_pairs_hook=_unique)
    if type(result) is not dict:
        raise ValueError
    if role == "build" and set(result) == {"rules"}:
        rules = offer_rules.validate(topic, result["rules"])
        if rules and all(label != "generic" for _, _, label in rules):
            return dict(rules=rules)
    elif role == "design" and set(result) == {"focus"} and result["focus"] in FOCUS:
        return result
    elif (role in ("review", "flash_review") and set(result) == {"choice", "witness"}
          and result["choice"] in CHOICES and type(result["witness"]) is int
          and 0 <= result["witness"] <= 15):
        return result
    raise ValueError


def call(store, role, packet, guard):
    """Return a typed proposal only. The caller checks semantics and authority."""
    expert = role not in _FLASH_ROLES
    model = senior.configured() if expert else senior.FLASH
    key = senior.audit_key() if expert else os.getenv("DEEPSEEK_API_KEY", "").strip()
    if expert and key:
        key = _credential(key)
        if not key:
            return "auth", None
    budget = senior.limits()
    if not budget or not key or (expert and model not in senior.PRICES):
        return "off", None
    cap = 1800 if expert else 500
    try:
        topic, body = _payload(role, packet, model, cap)
    except (ValueError, TypeError, KeyError):
        return "invalid", None
    host, path = ("api.openai.com", "/v1/responses") if expert else ("api.deepseek.com", "/chat/completions")
    ip, op = senior.PRICES[model] if expert else (0.30, 1.20)
    limit = ((len(body) + 1024) * ip + cap * op) / 1e6
    if limit > MAX_USD:
        return "budget", None
    if store.is_paused() or not guard():
        return "deferred", None
    rid = store.reserve_usage(limit, 100, *budget)
    if rid is None:
        return "budget", None
    sent, usage, code, result = False, None, "uncertain", None
    status, reason = 0, "-"
    try:
        with closing(http.client.HTTPSConnection(host, timeout=90 if expert else 45)) as conn:
            conn.connect()
            with store._db_lock:
                if store.is_paused() or not guard():
                    return "deferred", None
                sent = True
                conn.request("POST", path, body, {"Content-Type": "application/json",
                                                  "Authorization": "Bearer " + key})
            response = conn.getresponse()
            status = response.status
            raw = response.read(_LIMIT + 1)
            if response.status in _REJECT:
                sent, code, reason = False, _REJECT[status], "other"
                try:
                    error = json.loads(raw, object_pairs_hook=_unique)["error"]
                    if type(error) is dict:
                        detail = error.get("code")
                        if type(detail) is str:
                            code = senior._ERRORS.get(detail, code)
                        for value in (detail, error.get("type")):
                            if type(value) is str and value in _REASONS:
                                reason = value
                                break
                except (KeyError, ValueError, TypeError, RecursionError):
                    pass
            elif response.status == 200 and len(raw) <= _LIMIT:
                data = json.loads(raw, object_pairs_hook=_unique)
                counts = data.get("usage") or {}
                a = counts.get("input_tokens" if expert else "prompt_tokens")
                b = counts.get("output_tokens" if expert else "completion_tokens")
                if type(a) is int and type(b) is int and 0 < a <= len(body) + 1024 and 0 < b <= cap:
                    usage = (a, b, (a * ip + b * op) / 1e6)
                    code = "invalid"
                    result = _decode(role, topic, model, data)
                    if role == "flash_review" and result["witness"] != _example(topic,packet)["case_id"]:
                        raise ValueError("Wrong observation")
                    code = "done"
    except (http.client.HTTPException, OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        if not sent:
            code = "provider"
    finally:
        if sent:
            store.complete_usage_reservation(rid, model, *(usage or (0, 0, limit)), uncertain=not usage)
        else:
            store.release_usage_reservation(rid)
    if code == "done" and (store.is_paused() or not guard()):
        code, result = "uncertain", None
    if expert:
        if code == "done":
            senior.USED = model
        processes.audit_status("queued" if code == "done" else code)
    LOG.info("BuildModel v1 role=%s model=%s result=%s in=%s out=%s http=%d reason=%s",
             role, model, code, usage[0] if usage else "-", usage[1] if usage else "-", status, reason)
    return code, result if code == "done" else None
