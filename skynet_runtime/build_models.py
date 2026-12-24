"""Strict Astra command transport. No arbitrary text, source code or user data.

The controller must persist its intent before calling and reconcile uncertain
outcomes. The transport owns the spend reservation for this attempt only.
"""
from contextlib import closing
import http.client
import json
import logging
import re

from . import offer_rules, processes, senior


LOG = logging.getLogger("skynet")
COMMANDS = ("priority", "examples", "hold")
PROBES = (3, 12, 2, 8)
ALGORITHMS = ("dispatch", "prospects", "delivery", "cadence")
CHOICES = ("a", "b", "neither")
MAX_USD = 0.13
_LIMIT = 262144
_REJECT = {400: "parameters", 401: "auth", 402: "quota", 403: "auth", 404: "model", 429: "rate"}
_REASONS = frozenset(senior._ERRORS) | {
    "insufficient_permissions", "permission_denied", "access_denied",
    "ip_not_authorized", "invalid_authentication", "missing_api_key", "account_deactivated",
    "organization_deactivated", "invalid_organization", "invalid_project",
}
_ROLES = {
    "lead": ("Direct one local CSV rule compilation. Choose priority for compact ordered rules, "
             "examples for explicit input cases, or hold for an inconsistent spec. Choose one "
             "high-risk probe: 3 repeated address, 12 empty amount, 2 malformed address, "
             "8 malformed amount. Prefer the highest-priority ambiguity in the spec."),
    "review": ("Independently review two anonymous CSV findings for the supplied synthetic case. "
               "Choose the finding that correctly describes the data. An email shared by rows is "
               "a duplicate. A blank amount is missing. A malformed nonblank value is a format error. "
               "If ambiguous choose neither. Return the supplied integer case_id as witness."),
    "dispatch": ("Select exactly one available local algorithm from options, in owner priority order. "
                 "dispatch checks task scheduling, prospects checks private project drafts, delivery "
                 "tests sample deliverables, cadence tests media timing. Prefer the earliest eligible "
                 "option. Use hold if no option is appropriate. No outreach or changes to access."),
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


def _contract(role, packet):
    """Rebuild outbound input from constants. Bind accepted output to this exact request."""
    if role not in _ROLES or type(packet) is not dict:
        raise ValueError
    if role == "dispatch":
        options = packet.get("options")
        if (set(packet) != {"options"} or type(options) is not list
                or not 1 <= len(options) <= len(ALGORITHMS)
                or any(type(k) is not str or k not in ALGORITHMS for k in options)
                or len(set(options)) != len(options)):
            raise ValueError
        return dict(options=list(options)), dict(command=(*options, "hold"))
    topic = next((k for k in ("CRM", "Таблицы") if packet.get("spec") == offer_rules.specification(k)), None)
    if not topic:
        raise ValueError
    if role == "lead" and set(packet) == {"spec"}:
        return dict(spec=offer_rules.specification(topic)), dict(command=COMMANDS, probe=PROBES)
    if role == "review" and set(packet) == {"spec", "a", "b"}:
        case = _example(topic, {key:offer_rules.validate(topic, packet[key]) for key in ("a", "b")})
        return case, dict(choice=CHOICES, witness=(case["case_id"],))
    raise ValueError


def _payload(role, packet, model, cap):
    public, fields = _contract(role, packet)
    props = {name:dict(type="integer" if type(options[0]) is int else "string", enum=options)
             for name, options in fields.items()}
    schema = dict(type="object", properties=props, required=list(props), additionalProperties=False)
    body = dict(model=model, store=False, max_output_tokens=cap, reasoning=dict(effort="low"),
                instructions=_ROLES[role], input=json.dumps(public, separators=(",", ":")),
                text=dict(format=dict(type="json_schema", name="skynet_command", strict=True, schema=schema)))
    return fields, json.dumps(body, separators=(",", ":")).encode()


def _unique(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError
    return value


def _decode(fields, model, data):
    if data["status"] != "completed" or not re.fullmatch(re.escape(model) + r"(-\d{4}-\d\d-\d\d)?", data["model"]):
        raise ValueError
    msg, = (item for item in data["output"] if item["type"] != "reasoning")
    item, = msg["content"]
    if (msg["type"] != "message" or msg["role"] != "assistant" or msg.get("tool_calls")
            or msg.get("function_call") or item["type"] != "output_text" or type(item["text"]) is not str):
        raise ValueError
    result = json.loads(item["text"], object_pairs_hook=_unique)
    if type(result) is not dict or result.keys() != fields.keys():
        raise ValueError
    for name, choices in fields.items():
        if type(result[name]) is not type(choices[0]) or result[name] not in choices:
            raise ValueError
    return result


def _rejection(status, raw):
    """Only constant reason labels may leave the transport, including on HTTP 401."""
    code = _REJECT[status]
    try:
        error = json.loads(raw, object_pairs_hook=_unique)["error"]
    except (KeyError, ValueError, TypeError, RecursionError):
        return code, "other"
    if type(error) is not dict:
        return code, "other"
    detail = error.get("code")
    if type(detail) is str and status != 401:
        code = senior._ERRORS.get(detail, code)
    for value in (detail, error.get("type")):
        if type(value) is str and value in _REASONS:
            return code, value
    if status == 401 and type(error.get("message")) is str:
        message = error["message"].lower()
        for label, markers in (
            ("invalid_api_key", ("incorrect api key", "invalid api key", "api key has been revoked")),
            ("missing_api_key", ("didn't provide an api key", "missing api key", "missing bearer")),
            ("ip_not_authorized", ("ip not authorized", "ip is not allowed", "ip allowlist")),
            ("invalid_organization", ("member of an organization", "organization header")),
        ):
            if any(marker in message for marker in markers):
                return code, label
    return code, "other"


def call(store, role, packet, guard):
    """Return a typed proposal only. The caller checks semantics and authority."""
    model = senior.MODEL
    key = senior.audit_key()
    budget = senior.limits()
    if senior.configured() != model or not key or not budget:
        return "off", None
    key = _credential(key)
    if not key:
        return "auth", None
    cap = 1800
    try:
        fields, body = _payload(role, packet, model, cap)
    except (ValueError, TypeError, KeyError):
        return "invalid", None
    ip, op = senior.PRICES[model]
    limit = ((len(body) + 1024) * ip + cap * op) / 1e6
    if limit > MAX_USD:
        return "budget", None

    def ready():
        return (not store.is_paused() and guard() and senior.configured() == model
                and senior.limits() == budget and _credential(senior.audit_key()) == key)

    if not ready():
        return "deferred", None
    rid = store.reserve_usage(limit, 100, *budget)
    if rid is None:
        return "budget", None
    sent, usage, code, result = False, None, "uncertain", None
    status, reason = 0, "-"
    try:
        with closing(http.client.HTTPSConnection("api.openai.com", timeout=90)) as conn:
            conn.connect()
            with store._db_lock:
                if not ready():
                    return "deferred", None
                sent = True
                conn.request("POST", "/v1/responses", body, {"Content-Type": "application/json",
                                                            "Authorization": "Bearer " + key})
            response = conn.getresponse()
            status = response.status
            raw = response.read(_LIMIT + 1)
            if status in _REJECT:
                sent = False
                code, reason = _rejection(status, raw)
            elif status == 200 and len(raw) <= _LIMIT:
                data = json.loads(raw, object_pairs_hook=_unique)
                counts = data.get("usage") or {}
                a, b = counts.get("input_tokens"), counts.get("output_tokens")
                if type(a) is int and type(b) is int and 0 < a <= len(body) + 1024 and 0 < b <= cap:
                    usage = (a, b, (a * ip + b * op) / 1e6)
                    code = "invalid"
                    result = _decode(fields, model, data)
                    code = "done"
    except (http.client.HTTPException, OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        if not sent:
            code = "provider"
    finally:
        if sent:
            store.complete_usage_reservation(rid, model, *(usage or (0, 0, limit)), uncertain=not usage)
        else:
            store.release_usage_reservation(rid)
    if code == "done" and not ready():
        code, result = "uncertain", None
    if code == "done":
        senior.USED = model
    processes.audit_status("queued" if code == "done" else code)
    LOG.info("BuildModel v1 role=%s model=%s result=%s in=%s out=%s http=%d reason=%s",
             role, model, code, usage[0] if usage else "-", usage[1] if usage else "-", status, reason)
    return code, result if code == "done" else None
