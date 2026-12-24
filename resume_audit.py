"""Rebuild the development handoff offline. No write operation, provider or shell."""
import json
from pathlib import Path
import sys
import audit_source
from skynet_runtime import audit, audit_resume, capability_gap, owner_plan


def render():
    root=Path(__file__).resolve().parent
    plan=audit.PLAN
    criteria=audit.stage_checks()
    text,steps,first,outcomes,_=audit_source.extract()
    state,tracks,changed=audit_resume.read(plan)
    if changed:
        raise ValueError("Recheck changed evidence: "+", ".join(changed))
    if (steps!=audit.STEPS or first!=plan["first"] or outcomes!=[s["outcome"] for s in plan["stages"]]
            or text!=(root/plan["source"]["text"]).read_text(encoding="utf-8")):
        raise ValueError("Source and plan disagree")
    agenda=owner_plan.checked(json.loads((root/"skynet_runtime/owner_agenda.json").read_text()))
    verified={i:r["scope"] for i,r in state.items() if r["state"]=="bench"}
    brief=audit.next_brief(agenda,{},{},verified)
    lines=["# Skynet · ЭТАП 2 · продолжение аудита", "",
           "[Руководство](AUDIT.md) · [Полный текст](audits/2026-12-22.md) · [Оригинал](audits/2026-12-22.docx) · "
           "[Подтверждения и история](skynet_runtime/audit_checkpoint.json) · [Сводка работы](HANDOFF.md)",
           "", "Снимок разработки "+plan["version"]+". Состояние сервера и проверки последнего коммита сверяются отдельно. "
           "«На стенде» относится только к указанному результату. «Нет отметки» означает отсутствие подтверждения в этом журнале.",
           "", "## Следующая работа", ""]
    if brief:
        lines.extend([f'**№{brief["number"]} · {brief["goal"]}.** {brief["check"]}',""])
    else:
        lines.extend(["Активного задания нет. Сверить поручение и его зависимости.",""])
    lines += ["| Направление | Шаг | Что подтвердить |","|---|---|---|"]
    lines += [f"| {name} | №{n} | {goal} |" for name,n,goal in tracks]
    lines.extend(["","## Выявленные пробелы",""])
    report=capability_gap.project_report()
    for gap in report["gaps"]:
        lines += [f'**№{gap["step"]} · {gap["goal"]}**',"",gap["inputs"]+" "+gap["output"],
                  "",gap["acceptance"]+" "+gap["rollback"],"",
                  "Это результат проверки действующих обработчиков кандидата. Изолированные прототипы учитываются отдельно.",""]
    for i,stage in enumerate(plan["stages"]):
        lines += ["## "+stage["name"],"","| № | Задача | Состояние | Результат и граница | Критерий ЭТАПА 2 |","|---|---|---|---|---|"]
        for n in range(10*i+1,10*i+11):
            r=state[n]
            scope=r.get("scope","")
            note=scope+". "+r["next"] if scope else "—"
            lines.append(f'| {n} | {steps[n]} | {audit_resume.LABEL[r["state"]]} | {note} | {criteria[n]} |')
        lines.append("")
    return "\n".join(lines)


if __name__=="__main__":
    try:
        report=render()
        if "--check" in sys.argv:
            if report!=(Path(__file__).with_name("AUDIT_PROGRESS.md")).read_text(encoding="utf-8"):
                raise ValueError("Stale handoff")
        else:
            sys.stdout.write(report)
    except ValueError as exc:
        sys.exit(str(exc))
