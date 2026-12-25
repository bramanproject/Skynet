"""Skynet's development handoff. No shell, model, release or GitHub permissions.

A single trusted controller supplies observations, checkpoints each returned
state before acting and checks its receipt again before writes. The checksum
detects accidents, not forgery. Never infer authorization from a checkpoint.
"""
from copy import deepcopy
from hashlib import sha256
import json
import re
import sys

from .development_goals import goals


LEASE = 50 * 60
AUDIT_INTERVAL = 6 * 3600
INSTRUCTIONS = {
    "analyse": "Старший аналитик. Выбери один новый проверяемый результат. Сопоставь с планом "
               "и существующим кодом. Сначала получи независимый пример, который сейчас не проходит. "
               "Передай разработчику критерий, вход, ограничения и условие остановки.",
    "implement": "Разработка. Реализуй согласованный результат в изоляции. Проверь исходный пример, "
                 "ошибки, отмену и перезапуск. Сохрани только проверенное изменение в рабочем PR.",
    "review": "Контроль качества. Передай независимой модели перемешанные обезличенные варианты "
              "без подсказки. Воспроизведи её пример на обеих версиях. Проверь текущий SHA и CI. "
              "Верни замечание разработчику или зафиксируй подтверждение.",
}
AUDIT = ("Проведи контрольную сверку с планом. Что создано, где понадобился оператор, какие "
         "результаты повторились? Скорректируй следующий критерий без изменения полномочий.")


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def _hex(value, size=40):
    return type(value) is str and re.fullmatch("[0-9a-f]{%d}" % size, value) is not None


_MARK = "<!-- skynet-cycle-v1 "
_CAUSES = {
    "regression": "Проверь регрессию на примере рецензента.",
    "ci": "Воспроизведи падение CI на проверяемом изменении.",
    "missing": "Добавь отсутствующий случай из критерия.",
    "unknown": "Сверь причину с подтверждением в журнале.",
}


def marker(state):
    """Encode only validated controller fields. Never store a model response."""
    if type(state) is not dict:
        raise ValueError("Missing state")
    _load(state)
    return _MARK + json.dumps(state, sort_keys=True, separators=(",", ":")) + " -->"


def checkpoint(body):
    if type(body) is not str or body.count(_MARK) != 1:
        raise ValueError("Expected one checkpoint")
    part, sep, _ = body.split(_MARK)[1].partition(" -->")
    state = json.loads(part)
    if not sep or marker(state) != _MARK + part + sep:
        raise ValueError("Non-canonical checkpoint")
    return state


def _load(state):
    if state == "new":
        return dict(v=1, clock=0, audit=None, seq=0, active=None, closed={})
    if type(state) is not dict:
        raise ValueError("Expected existing checkpoint")
    s = deepcopy(state)
    stamp = s.pop("stamp", None)
    if (set(s) != {"v","clock","audit","seq","active","closed"} or type(s["v"]) is not int or s["v"] != 1
            or stamp != digest(s) or type(s["closed"]) is not dict
            or any(not _hex(k, 64) or type(v) is not dict or set(v) != {"status", "proof"}
                   or v["status"] not in ("done", "blocked") or not _hex(v["proof"], 64)
                   for k, v in s["closed"].items())
            or any(type(s[k]) is not int or s[k] < 0 for k in ("clock","seq"))
            or (s["audit"] is not None and type(s["audit"]) is not int)):
        raise ValueError("Invalid checkpoint")
    job = s["active"]
    if job is not None and (type(job) is not dict or
            set(job) != {"key","phase","head","base","attempt","until","token","run","step","proof","cause"}
            or type(job["step"]) is not int or not 1 <= job["step"] <= 100
            or job["cause"] not in _CAUSES or not _hex(job["proof"], 64)
            or not all(_hex(job[k]) for k in ("head","base"))
            or not all(_hex(job[k],64) for k in ("token","key"))
            or job["key"] in s["closed"] or job["phase"] not in (*INSTRUCTIONS, "ci")
            or type(job["attempt"]) is not int or job["attempt"] not in (1,2)
            or type(job["until"]) is not int or type(job["run"]) is not int
            or (job["run"] <= 0 if job["phase"] == "review" else job["run"] != 0)):
        raise ValueError("Invalid work record")
    return s


def advance(*, state, now, head, base, main, policy, paused, ci=None, busy=False, event=None):
    """One transition. All SHA, CI, identity and policy facts are externally verified."""
    if (type(now) is not int or now <= 0 or not all(_hex(x) for x in (head,base,main))
            or type(policy) is not dict or policy.get("mode") != "local" or paused is not False
            or policy.get("sha") != main or type(policy.get("at")) is not int
            or not 0 <= now-policy["at"] < 900):
        return dict(action="stop", state=state)
    s = _load(state)
    if now < s["clock"]:
        raise ValueError("Out-of-order clock")
    if busy is not False:
        return dict(action="wait", state=state)
    objectives = {item["key"]: item for item in goals()}
    job = s["active"]
    due = s["audit"] is None or now-s["audit"] >= AUDIT_INTERVAL

    # A valid direct child can update the audit. Its parent acceptance test
    # remains binding until that child has been checked.
    if job and job["key"] not in objectives and job["phase"] in ("ci", "review"):
        objectives[job["key"]] = prior = dict(
            step=job["step"], goal="Проверить изменение по исходной постановке.",
            check="Сверь критерий родителя с сохранённым отпечатком " + job["proof"])
    else:
        prior = None

    def result(action, **data):
        # Passive polls do not produce new receipts or count as progress.
        if s != _load(state):
            s["clock"] = now
        return dict(action=action, audit=due, audit_request=AUDIT if due else "",
                    state=dict(s, stamp=digest(s)), **data)

    def issue(phase, key, attempt, run=0, *, proof=None, cause="unknown"):
        item = objectives[key]
        s["seq"] += 1
        token = digest([s["seq"], head, base, key, phase, attempt, run])
        s["active"] = dict(key=key, phase=phase, head=head, base=base, attempt=attempt,
                           until=now+LEASE, token=token, run=run, step=item["step"],
                           cause=cause, proof=proof or (job["proof"] if job and job["key"] == key else key))
        if phase == "ci":
            return result("wait_ci", token=token, step=item["step"])
        request = (f'{INSTRUCTIONS[phase]}\nЭТАП 2 · №{item["step"]}. {item["goal"]}\n'
                   f'Приёмка. {item["check"]}\nВерсия {head}. Попытка {attempt} из 2.')
        if attempt == 2:
            request += " Исключи прежний способ. " + _CAUSES[cause]
        return result(phase, token=token, request=request, step=item["step"])

    def select():
        for key in objectives:
            if key not in s["closed"]:
                return issue("analyse", key, 1)
        return result("idle")

    def close(status, proof, defer=False):
        s["closed"][job["key"]] = dict(status=status, proof=proof)
        s["active"] = None
        if defer:
            return result("deferred" if status == "blocked" else "ready")
        return select()

    def retry(proof, cause):
        if job["attempt"] == 2 or prior:
            return close("blocked", proof)
        return issue("analyse", job["key"], 2, proof=proof, cause=cause)

    if not job and type(event) is dict and event.get("kind") == "reopen":
        key, proof = event.get("key"), event.get("proof")
        old = s["closed"].get(key)
        if (not old or old["status"] != "blocked" or key not in objectives
                or not _hex(proof, 64) or proof == old["proof"]):
            raise ValueError("Missing new evidence")
        del s["closed"][key]
        return issue("analyse", key, 1, proof=proof)

    if event is not None:
        if type(event) is not dict or not job or event.get("token") != job["token"]:
            raise ValueError("Stale receipt")
        kind = event.get("kind")
    else:
        kind = None
    if not job:
        return select()

    key, phase = job["key"], job["phase"]
    same = (job["head"], job["base"]) == (head, base)
    ci_current = (type(ci) is dict and ci.get("sha") == head and type(ci.get("run")) is int
                  and ci["run"] > 0 and ci.get("status") in ("success", "failure"))
    if event is not None:
        if kind == "built":
            if (phase != "implement" or event.get("parent") != job["head"]
                    or head == job["head"] or base != job["base"]):
                raise ValueError("Unknown write outcome")
            objectives.setdefault(key, dict(step=job["step"]))
            return issue("ci", key, job["attempt"])
        if not _hex(event.get("proof"), 64):
            raise ValueError("Need a verified evidence fingerprint")
        proof = event["proof"]
        if kind in ("blocked", "defer"):
            return close("blocked", proof, defer=kind == "defer")
        if not same or key not in objectives:
            raise ValueError("Reconcile changed inputs")
        if kind == "designed" and phase == "analyse":
            if due and event.get("audited") is True:
                s["audit"] = now
                due = False
            return issue("implement", key, job["attempt"], proof=proof, cause=job["cause"])
        if phase == "review" and kind in ("resume", "verified", "failed"):
            if not ci_current or ci["run"] != job["run"] or ci["status"] != "success":
                raise ValueError("Review requires the original successful CI run")
        if kind == "verified" and phase == "review":
            if event.get("independent") is not True or event.get("reproduced") is not True:
                raise ValueError("Independent evidence and current CI required")
            return close("done", proof, defer=event.get("handoff") is True)
        if kind == "failed" and phase != "ci":
            cause = event.get("cause")
            return retry(proof, cause if cause in _CAUSES else "unknown")
        if kind == "resume" and now >= job["until"] and phase != "ci":
            # Only after a trusted lookup establishes no effect. Never blindly resend.
            if job["attempt"] == 2:
                return close("blocked", proof)
            return issue(phase, key, 2, job["run"])
        raise ValueError("Incompatible result")

    if not same or key not in objectives:
        return result("reconcile", token=job["token"])
    if phase == "ci":
        if not ci_current:
            live = (type(ci) is dict and ci.get("sha") == head
                    and ci.get("status") in ("in_progress", "queued", "waiting"))
            if not live and now >= job["until"]:
                return result("reconcile", token=job["token"])
            return result("wait_ci", token=job["token"])
        if ci["status"] == "failure":
            return retry(digest([head, ci["run"], "failure"]), "ci")
        return issue("review", key, job["attempt"], ci["run"])
    if now >= job["until"]:
        return result("reconcile", token=job["token"])
    return result("wait")


if __name__ == "__main__":
    inputs = json.load(sys.stdin)
    if "body" in inputs:
        if "state" in inputs:
            raise ValueError("Ambiguous state")
        inputs["state"] = checkpoint(inputs.pop("body"))
    outcome = advance(**inputs)
    if type(outcome["state"]) is dict:
        outcome["marker"] = marker(outcome["state"])
    print(json.dumps(outcome, ensure_ascii=False, sort_keys=True))
