"""Audit 20. Rebuild an offline request from trusted local sources after a switch.

The controller supplies a fresh plan, verified progress and the checkpoint it
retained locally. No provider invocation, authorization or copying of private
notes to prompts. The checkpoint detects drift, it does not authenticate callers.
"""
from skynet_runtime import audit, decision_lookup, mission, owner_plan, project_memory
from skynet_runtime.model_turn import Turn


def _snapshot(store, owner, plan, completed, limit):
    owner_plan.checked(plan)
    brief = audit.next_brief(plan, {}, {}, completed)
    if not brief or audit.CHANGED:
        raise ValueError("No current audit goal")
    system = "\n".join((mission.MISSION, mission.RULES, mission.WORKSTREAMS,
                        "Только анализ. Без вызова инструментов, отправок, расходов и изменения данных."))
    task = f'№{brief["number"]} · {brief["goal"]}\n{brief["check"]}'
    turn = Turn.capture([dict(role="system", content=system), dict(role="user", content=task)], limit)

    # Take one read snapshot of pause state and the owner's local project notes.
    with store._db_lock:
        store.db.execute("BEGIN")
        try:
            if store.is_paused():
                raise ValueError("Paused")
            notes = project_memory.records(store, owner, "skynet")
            if decision_lookup.warnings(notes, store.today()):
                raise ValueError("Review local decisions first")
            stamp = mission.plan_version([owner, plan, notes, brief, turn.transcript, limit])
        finally:
            store.db.rollback()
    return stamp.hex(), turn


def checkpoint(store, owner, plan, completed, *, limit):
    return _snapshot(store, owner, plan, completed, limit)[0]


def restore(store, owner, plan, completed, *, limit, expected, model, profile):
    stamp, turn = _snapshot(store, owner, plan, completed, limit)
    if type(expected) is not str or stamp != expected:
        raise ValueError("Stale checkpoint")
    return turn.request(model, profile=profile)
