"""Bounded offline checks and a data-only handoff. No model or network access."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import hashlib
import json

TRACKS = {
    "director": ("dialogue-routing", "dialogue-output", "director-control"),
    "workspace": ("queue-recovery", "invoice-queue"),
    "delivery": ("crm-csv", "invoice-check"),
    "commercial": ("order-screen", "order-margin"),
}


from contextvars import ContextVar

_failure = ContextVar("skill_failure", default=None)
CODES = frozenset(("file-name", "path-boundary", "module-list", "start", "stop",
                   "negation", "publish", "plain", "markup", "unavailable",
                   "screen-draft", "screen-closed", "screen-deposit", "screen-fee",
                   "screen-review", "margin-net"))


def condition(name, ok):
    if not ok and name in CODES:
        _failure.set(name)
    return ok


def _check(exercise, key, seed):
    token = _failure.set(None)
    try:
        value = exercise(key, seed)
        if type(value) is bool:
            return value, _failure.get() if not value else None
    except Exception:
        pass
    finally:
        _failure.reset(token)
    return None, "unavailable"


def examine(exercise, seed, *, uncertain=None, failures=None):
    # Workers receive only fixed skill identifiers and a synthetic seed.
    def run(keys):
        results = {}
        for key in keys:
            results[key] = _check(exercise, key, seed)
        return results

    with ThreadPoolExecutor(max_workers=3, thread_name_prefix="local-skill") as pool:
        outcomes = {key: ok for group in pool.map(run, TRACKS.values()) for key, ok in group.items()}
    if failures is not None:
        failures.update({k: code for k, (_, code) in outcomes.items() if code})
    outcomes = {k: value for k, (value, _) in outcomes.items()}
    if uncertain is not None:
        uncertain.update(k for k,v in outcomes.items() if v is None)
    return {k:v is True for k,v in outcomes.items()}


def replay(request, exercise, seed, uncertain=()):
    """Repeat the same synthetic check once. Infrastructure errors prove nothing."""
    result = {}
    for item in request["issues"]:
        key = item["skill"]
        if key in uncertain:
            result[key] = "unknown"
            continue
        value, code = _check(exercise, key, seed)
        same = code == request.get("conditions", {}).get(key)
        result[key] = "failed" if value is False and same else "passed" if value is True else "unknown"
    return result


def plan(request):
    return {row["skill"]: "compare" if request.get("replay", {}).get(row["skill"]) == "failed"
            else "reproduce" for row in request["issues"]}


def failure_days(current, key, version):
    """Shared UTC streak for the repair backlog and independent review."""
    dates = []
    for row in (current, *reversed(current.get("history", []))):
        if (row.get("failures", {}).get(key) != current.get("failures", {}).get(key)
                or row.get("versions", {}).get(key) != version
                or row.get("checks", {}).get(key) is not False):
            break
        try:
            day = date.fromisoformat(row["day"])
        except (KeyError, ValueError, TypeError):
            break
        if dates and (dates[-1]-day).days != 1:
            break
        dates.append(day)
    return [day.isoformat() for day in dates]


def packet(snapshot, skills, *, choices=None):
    """Only consecutive observations of the same version qualify. Never copy error text."""
    current = snapshot
    issues = []
    for track, keys in TRACKS.items():
        for key in keys:
            if snapshot.get("actions", {}).get("repair-"+key) == "decided":
                continue
            version = skills[key][1]
            days = len(failure_days(current, key, version))
            if days >= 2:
                issues.append(dict(track=track, skill=key, version=version, days=days))
    report = {"schema":"skill-review-v1", "issues":issues}
    if issues:
        conditions = {r["skill"]: snapshot["failures"][r["skill"]] for r in issues
                      if snapshot.get("failures", {}).get(r["skill"]) in CODES}
        if conditions:
            report["conditions"] = conditions
        # Two separate incidents of equal duration must not accept the same reply.
        evidence = {row["skill"]: snapshot["replay"][row["skill"]] for row in issues
                    if snapshot.get("replay", {}).get(row["skill"]) in ("failed","passed","unknown")}
        if evidence:
            report["replay"] = evidence
        source = json.dumps([snapshot["day"], issues] + ([evidence] if evidence else []) + ([conditions] if conditions else []), sort_keys=True).encode()
        report["case"] = hashlib.sha256(source).hexdigest()
        # Priority changes delivery order, never the identity of the evidence.
        from .agenda import preferences, rank
        if choices is None:
            choices = preferences()
        order = {key: i for i, key in enumerate(skills)}
        issues.sort(key=lambda r: (rank(r["skill"], choices), -r["days"], order[r["skill"]]))
    return report


def preview(snapshot, skills):
    report = packet(snapshot, skills)
    if not report["issues"]:
        return "Повторных сбоев навыков для разбора нет."
    lines = ["Локальное задание старшей модели. Отправки не было."]
    actions = plan(report)
    for row in report["issues"]:
        lines.append(f"{skills[row['skill']][0]} · версия {row['version']} · дней со сбоем {row['days']}.")
        lines.append("Сбой повторился. Сравнить варианты исправления." if actions[row["skill"]] == "compare"
                     else "Повтор не подтверждён. Сначала воспроизвести.")
    lines.append("Предложи причину, независимый проверочный пример и условие отката.")
    return "\n".join(lines)

def rehearse(store, reviewer):
    """Offline harness only. Callers supply a local fake, never a model client."""
    from .learning import SKILLS
    key = "skill-review-rehearsal:v1"
    if store.is_paused():
        return "paused"
    request = packet(store.learning_snapshot(), SKILLS)
    if not request["issues"]:
        return "clear"
    case = request["case"]
    with store._db_lock:
        prior = store.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if prior and json.loads(prior[0])["case"] == case:
            return "duplicate"
    allowed = {item["skill"] for item in request["issues"]}
    try:
        reply = reviewer(request)
    except TimeoutError:
        return "timeout"
    except (ValueError, OSError, RuntimeError):
        return "unavailable"
    # A partial answer must never close the entire incident. Preserve the
    # original single-skill format for existing offline callers.
    if type(reply) is not dict or reply.get("case") != case:
        return "rejected"
    if set(reply) == {"case", "skill", "recommendation"}:
        answers = [{"skill": reply["skill"], "recommendation": reply["recommendation"]}]
    elif set(reply) == {"case", "answers"}:
        answers = reply["answers"]
    else:
        return "rejected"
    if type(answers) is not list or len(answers) != len(allowed):
        return "rejected"
    validated = {}
    for answer in answers:
        if type(answer) is not dict or set(answer) != {"skill", "recommendation"}:
            return "rejected"
        skill, action = answer["skill"], answer["recommendation"]
        if (type(skill) is not str or skill not in allowed or skill in validated
                or type(action) is not str or action not in ("reproduce", "compare", "abstain")):
            return "rejected"
        validated[skill] = action
    reply = {"case": case, "answers": [
        {"skill": skill, "recommendation": validated[skill]} for skill in sorted(validated)
    ]}
    # Recheck after the simulated delay. No code, permissions or queue changes.
    with store._db_lock, store.db:
        store.db.execute("BEGIN IMMEDIATE")
        if store.is_paused() or packet(store.learning_snapshot(), SKILLS).get("case") != case:
            return "stale"
        current = store.db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if current and json.loads(current[0])["case"] == case:
            return "duplicate"
        store.db.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",
                         (key,json.dumps(reply)))
    return "recorded"
