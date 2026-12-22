"""Small independent examples for a CRM transformation. No external input or authority."""
from .acceptance_cases import Layout, BASIC, WIDE, UNKNOWN, EXAMPLES, examples
import csv
from . import skill_cycle
from pilots.crm_audit import audit


def diagnose(layout, candidates):
    cases=tuple(examples(layout))
    for label,adapter in candidates:
        for raw,expected in cases:
            try:
                result=audit(adapter(raw))
            except (ValueError,csv.Error):
                result=None
            if result!=expected:
                break
        else:
            return dict(state="available",via=label,checks=len(cases))
    return dict(state="gap",step=32,
                goal="Выделить адрес и сумму в обезличенной выгрузке",
                inputs=f"CSV, столбцов {len(layout.headers)}. Соответствие полей требует проверки.",
                output="Только номера строк и причины ошибок. Значения не показывать.",
                acceptance="Повтор в строках 1 и 2, неверная сумма во второй, две ошибки в третьей. "
                           "Принять чистый пример. При дубле заголовка или обрыве строки отказать.",
                rollback="Оставить исходный режим двух колонок. Не угадывать соответствие полей.",
                checks=len(cases))


def review():
    adapters=[("strict",lambda raw:raw),("aliases",lambda raw:skill_cycle.normalize(raw,7))]
    from .crm_worker import select_columns
    adapters.append(("select",select_columns))
    return {name:diagnose(layout,adapters) for name,layout in EXAMPLES.items()}


def impact(index, target):
    """Use only the static import graph. Never load a target as a module."""
    if target not in index:
        raise ValueError("No matching module")
    seen={target}
    frontier=[target]
    while frontier:
        dep=frontier.pop()
        for module, imports in index.items():
            if module not in seen and dep in imports:
                seen.add(module)
                frontier.append(module)
    return dict(module=target,uses=sorted(index[target]),affected=sorted(seen-{target}))


def project_report():
    """Offline engineering view. A passing example alone is not release authority."""
    from pathlib import Path
    from inventory import scan
    links,_=scan(Path(__file__).parent)
    items=review()
    return dict(matches={k:v["via"] for k,v in items.items() if v["state"]=="available"},
                gaps=[dict(v,case=k,impact=impact(links,"crm_worker"))
                      for k,v in items.items() if v["state"]=="gap"])
