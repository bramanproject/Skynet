"""Read-only development briefs. Never copy a request, model output or private record."""
from concurrent.futures import ThreadPoolExecutor
from . import owner_plan

# Source id, scope, deliverable and acceptance. No executable task definitions.
SCOPES = {
    "routes-20261221": ("routes", "Сверить новую связь карты с приёмником",
                        "Проверить отправителя, схему, повтор, запоздалый ответ и отказ доступа"),
    "parallel-20261221": ("engineering", "Проверить независимость рабочих веток",
                          "Одновременные правки одного файла не должны затирать друг друга"),
    "media-20261221": ("media", "Подготовить контроль липсинка без отправки медиа",
                       "На синтетических таймкодах распознать сдвиг, пропуск кадра и неверную частоту"),
}


def prepare(item):
    key,revision = item
    area,goal,test = SCOPES[key]
    return dict(id=key, area=area, revision=revision, goal=goal, test=test,
                rollback="При регрессии или смене версии отклонить результат и заново сверить задачу")


def collect(revision):
    plan = owner_plan.current()
    if getattr(plan,"cached",False):
        return []
    ids = {t["id"] for t in plan.get("tasks",[]) if t["source"]=="chat" and t["status"] in owner_plan.ACTIVE}
    inputs = [(key,revision) for key in SCOPES if key in ids]
    if not inputs:
        return []
    with ThreadPoolExecutor(max_workers=3,thread_name_prefix="brief") as pool:
        return list(pool.map(prepare,inputs))


def current(data,revision, *, plan=None):
    if not revision or data.get("revision")!=revision or not data.get("enabled"):
        return []
    if plan is None:
        plan = owner_plan.current()
    # After restart the stored workshop and the restored plan can both be
    # stale even when the code revision is unchanged.
    if getattr(plan, "cached", False):
        return []
    saved = data.get("briefs")
    if not isinstance(saved, list):
        return []
    # The cache only confirms that a canonical brief was prepared. Replay
    # once in live plan order, ignoring stale or malformed siblings.
    result = []
    seen = set()
    for task in owner_plan.ordered(plan):
        key = task["id"]
        if task["source"] != "chat" or key not in SCOPES or key in seen:
            continue
        seen.add(key)
        expected = prepare((key, revision))
        if expected in saved:
            result.append(expected)
    return result
