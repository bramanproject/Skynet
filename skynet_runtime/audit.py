"""Owner-approved roadmap. Data and recommendations only, never permission to run code."""
import hashlib
import json
from pathlib import Path
from . import owner_plan, audit_resume

PLAN = json.loads(Path(__file__).with_name("audit_plan.json").read_text(encoding="utf-8"))
STEPS = {i: task for i, task in enumerate(
    (task for stage in PLAN["stages"] for task in stage["steps"]), 1)}
ROOT = "autonomy-20261221"
RECORDS, TRACKS, CHANGED = audit_resume.load(PLAN)
# Acceptance criteria supplement the approved roadmap, never its permissions.
STAGE_DIGEST = "843847bb3697884632076278838da7664a96f1073f63d5064363fa2dfc4e715e"


def stage_checks(root=audit_resume.ROOT):
    raw = (root / "audits/stage-2.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != STAGE_DIGEST:
        raise ValueError("Recheck stage criteria")
    guide = json.loads(raw)
    if (guide["baseline"] != PLAN["source"]["sha256"] or guide["stage"] != "ЭТАП 2"
            or set(guide["checks"]) != {str(n) for n in STEPS}
            or not all(type(v) is str and v.strip() for v in guide["checks"].values())):
        raise ValueError("Stage and roadmap disagree")
    return {n: guide["checks"][str(n)] for n in STEPS}


# These are local acceptance receipts. They do not assert completion of an owner goal.
LOCAL_CHECKS = {
    5:"goal_planner.expand", 6:"goal_planner.choose", 7:"test_blocked_service_does_not_stop_crm_or_loop",
    8:"test_combined_result_resumes_and_preserves_privacy", 9:"audit_work.cycle",
    10:"test_restart_with_previous_draft_and_live_agenda_no_duplicate_pr_or_model_call",
    61:"test_same_listing_separate_status_last_vote_and_expiry",
}
# Evidence is scoped to the named acceptance check. It conveys no runtime permission.
EVIDENCE = {1: "inventory.py", 2: "CAPABILITIES.md", 3: "audit.queue_view", 4: "audit.queue_view"}
# Dependencies reference numbered deliverables, not position in the first sprint.
NEEDS = {2:(1,), 3:(2,), 4:(3,), 5:(4,), 6:(5,), 7:(5,), 8:(5,), 9:(5,6,7,8), 10:(9,), 61:(3,), 22:(21,),
         23:(22,), 16:(11,), 17:(16,), 18:(17,), 19:(18,), 20:(15,19), 41:(2,), 42:(41,), 43:(42,), 45:(43,), 46:(42,), 44:(42,43,45,46),
         13:(11,12), 14:(12,13), 15:(13,14), 25:(23,), 26:(25,), 47:(44,46), 48:(47,), 49:(48,), 50:(49,), 51:(50,), 53:(51,), 54:(53,), 55:(54,), 62:(61,), 64:(61,62), 65:(64,)}
ACCEPT = {
    10: "Проверить перезапуск, ошибку и остановку при продолжении работ.",
    5: "Разложить два разных поручения на действия с зависимостями и проверяемым результатом. Остановить цикл.",
    6: "Сравнить пользу, срок и стоимость при равном приоритете владельца.",
    7: "При блокировке выбрать независимое разрешённое действие и сохранить причину.",
    8: "Не повторять один и тот же опыт при неизменных данных и результате.",
    9: "Проверить пустую очередь, перезапуск, отзыв разрешения и повторное получение результата.",
    61: "На двух разрешённых источниках объединить дубль, сохранить происхождение и раздельные статусы.",
    21: "На локальном стенде подтвердить разделение профилей и отсутствие доступа к учётным данным.",
    22: "Извлечь поля и кнопки двух тестовых страниц, игнорируя инструкции из содержимого.",
    23: "На стенде заполнить форму и сверить значения без отправки.",
    11: "После перезапуска восстановить решение с источником без смешения проектов.",
    16: "На двух имитаторах сохранить цели и лимиты при замене модели.",
    41: "Выявить отсутствующий инструмент на новом поручении, исключить существующий аналог.",
    42: "Составить задание с входом, выходом, независимым тестом и откатом.",
    43: "Определить зависимости и затронутые модули без исполнения файлов.",
    45: "Создать изолированную рабочую ветку для разных задач без перезаписи при конфликте.",
    46: "Независимо получить воспроизводимую неудачу до реализации и проверить новое решение.",
    44: "Собрать новую функцию из нескольких разрешённых операций за пределами выбора колонок. В изоляции получить отказ и успех без выпуска.",
}
ACCEPT.update({
    13:"По переформулировке найти единственное решение владельца в указанном проекте.",
    14:"Сохранить каждое решение в сводке и доступ к полной истории после перезапуска.",
    15:"Повторно проверить противоречия, номера источников и истечение срока в памяти одного проекта.",
    25:"На стенде перейти в карточку и вернуться без повторного ввода.",
    47:"Воспроизвести расхождение, подобрать поправку и отклонить её при регрессии.",
    62:"Различить пустой ответ, пропуск, сбой и устаревшие сведения за неделю.",
    26:"Проверить зависимые поля и возврат после одного предпросмотра без отправки.",
    64:"Разделить оценку времени и долю побед на сопоставимых завершённых откликах.",
    65:"Пересчитать время, комиссию и остаток при полной оплате на одной карточке.",
    48:"Проверить независимое обнаружение ошибки другой моделью вслепую. Сверить причину, пример и статическую проверку. Отдельно учесть повтор, отказ и отмену.",
    50:"Проверить новую функцию вне арифметики с независимой оценкой без ручной передачи.",
    55:"Проверить тренировку на новых данных и точечную очистку.",
    54:"Выбрать урок по повторным ошибкам и проверить критерий остановки.",
    53:"Подтвердить поведение нового инструмента по официальному примеру.",
    51:"Проверить повторное применение навыка для второй профессии и отказ после отзыва версии.",
    17:"Сверить журнал имитатора после потери подтверждения и проверить остаток.",
    18:"Передать обезличенные варианты независимому проверяющему и воспроизвести вывод.",
    19:"Измерить ошибки и стоимость успеха на закрытой выборке.",
    20:"Повторно собрать цель и ограничения по проверенным источникам после замены модели.",
})
AREAS = {17:"ai", 18:"ai", 19:"ai", 20:"memory", 27:"browser", 65:"sales", 66:"sales", 15:"memory", 14:"memory", 26:"browser", 64:"sales", 47:"engineer", 48:"engineer", 50:"engineer", 51:"engineer", 53:"engineer", 54:"engineer", 55:"engineer", 13:"memory", 25:"browser", 62:"sales", 61:"sales", 21:"browser", 22:"browser", 23:"browser", 11:"memory",
         16:"ai", 41:"engineer", 42:"engineer", 43:"engineer", 45:"engineer", 46:"engineer", 44:"engineer"}


def local_evidence(work):
    """Report partial progress without treating an exhausted failure as success."""
    completed = dict(EVIDENCE)
    if not work or work["remaining"]:
        return completed
    # Only skip the demonstrated scope. Never change the status of an owner task.
    for n in RECORDS:
        if n not in completed and RECORDS[n]["state"]=="bench":
            completed[n]=RECORDS[n]["scope"]
    completed.update(LOCAL_CHECKS)
    if work["unique"] is None:
        completed.pop(61, None)
    if "capabilities" in work["blocked"]:
        for n in (41,42,43):
            completed.pop(n,None)
    if "exports" in work["blocked"]:
        for n in (44,47):
            completed.pop(n,None)
    if work["blocked"] or work["held"]:
        for n in (7, 9, 10):
            completed.pop(n, None)
    # Discard stale build claims, including claims derived from a stale parent.
    for n in list(completed):
        if RECORDS.get(n,{}).get("state")=="stale":
            completed.pop(n,None)
    # A downstream receipt cannot overrule a changed prerequisite.
    return consistent(completed)


def consistent(completed):
    valid = dict(completed)
    while True:
        invalid = [n for n in valid if any(not valid.get(d) for d in NEEDS.get(n, ()))]
        if not invalid:
            return valid
        for n in invalid:
            del valid[n]


def queue_view(plan, graph, states, completed=EVIDENCE):
    """Project visible owner tasks, local DAG and audit milestones into one read-only tree."""
    completed = consistent(completed)
    rows = []
    done = {t["id"] for t in owner_plan.visible_tasks(plan) if t["status"] == "done"}
    for task in owner_plan.ordered(plan, active=False):
        key = task["id"]
        waiting = "after" in task and (not isinstance(task["after"], str) or task["after"] not in done)
        status = "waiting" if waiting and task["status"] in owner_plan.ACTIVE else task["status"]
        rows.append(dict(id=key, parent=None, state=status))
        if waiting or status != "doing" or task["source"] != "chat":
            continue
        for code, (owner, deps) in graph.items():
            if owner == key and code in states:
                rows.append(dict(id=key+"/"+code, parent=key, state=states[code],
                                 needs=[graph[d][0]+"/"+d for d in deps]))
        if key == ROOT and task.get("audit") == PLAN["version"]:
            sprint = [sub for num in PLAN["first"] for sub in ((6, 7, 8, 9) if num==9 else (num,))]
            for n in dict.fromkeys(sprint + list(ACCEPT) + list(STEPS)):
                missing = [d for d in NEEDS.get(n, ()) if not completed.get(d)]
                rows.append(dict(id=f"{key}/A{n:03}", parent=key, number=n,
                                 state="done" if completed.get(n) else "waiting" if missing else "ready",
                                 needs=[f"{key}/A{d:03}" for d in NEEDS.get(n, ())],
                                 evidence=completed.get(n, "")))
    return rows


def next_brief(plan, graph, states, completed=EVIDENCE, blocked=()):
    if getattr(plan, "cached", False) or not RECORDS:
        return {}
    rows = queue_view(plan, graph, states, completed)
    checks=dict(ACCEPT)
    for _,step,criterion in TRACKS:
        if step!=83:
            checks.setdefault(step,criterion)
    for row in rows:
        n = row.get("number")
        if n in checks and row["state"] == "ready" and n not in blocked:
            try:
                criterion = stage_checks()[n]
            except (OSError, ValueError, KeyError, TypeError):
                return {}  # No development brief from unverified criteria.
            return dict(number=n, area=AREAS.get(n, "core"), goal=STEPS[n],
                        check=checks[n]+" "+criterion, version=PLAN["version"])
    return {}
