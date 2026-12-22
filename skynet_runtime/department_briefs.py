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


def _ready_ids(plan):
    """Use the same prerequisites for new and previously prepared briefs."""
    done = {task["id"] for task in owner_plan.visible_tasks(plan)
            if task["status"] == "done"}
    seen = set()
    for task in owner_plan.ordered(plan):
        key = task["id"]
        if task["source"] != "chat" or key not in SCOPES or key in seen:
            continue
        if "after" in task:
            parent = task["after"]
            if not isinstance(parent, str) or parent not in done:
                continue
        seen.add(key)
        yield key


def collect(revision):
    plan = owner_plan.current()
    if getattr(plan,"cached",False):
        return []
    inputs = [(key, revision) for key in _ready_ids(plan)]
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
    for key in _ready_ids(plan):
        expected = prepare((key, revision))
        if expected in saved:
            result.append(expected)
    return result
