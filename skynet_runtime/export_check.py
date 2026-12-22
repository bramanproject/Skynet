"""Private two-table comparison. Learn only from fixed, non-user fixtures."""
from functools import lru_cache

from pilots.reconcile_exports import learn, repair


SIMPLE = (
    ("код;сумма\nK;1.10", "код;итог\nK;1.10", ()),
    ("код;сумма\nM;1", "код;итог\nM;2", (((1,), (1,), ("total",)),)),
)
LINES = (
    ("код;цена;штук\nA;1.25;1", "код;итог\nA;1.25", ()),
    ("код;цена;штук\nB;2;1", "код;итог\nB;3", (((1,), (1,), ("total",)),)),
)
FAILURE = ("код;цена;штук\nK;1.50;3", "код;итог\nK;4.50", ())
HOLDOUT = (
    "штук;цена;код\n2;0,10;A\n1;8;X\n3;0,20;A\n9;2;C",
    "итог;код\n0,80;A\n16;C\n2;Y",
    (((1,3), (1,), ("repeat_left",)), ((2,), (), ("missing_right",)),
     ((4,), (2,), ("total",)), ((), (3,), ("missing_left",))),
)
LABELS = {"missing_left":"нет слева","missing_right":"нет справа",
          "repeat_left":"повтор слева","repeat_right":"повтор справа","total":"разные итоги"}
HELP = ("Сверка двух обезличенных CSV. В первой строке /compare, затем первая таблица "
        "с шапкой код;сумма или код;цена;штук, разделитель --- на отдельной строке "
        "и таблица код;итог. До 30 строк данных с каждой стороны. Коды из латиницы, цифр, "
        "дефиса и подчёркивания. Суммы от нуля, до двух знаков после запятой. "
        "Повторы складываются и отмечаются отдельно. Пример — /compare demo.")


@lru_cache(maxsize=2)
def compiled(lines):
    if lines:
        return repair(LINES, FAILURE, HOLDOUT)
    return learn(SIMPLE)


def verify():
    compare = compiled(True)
    if (compare(*HOLDOUT[:2]) != HOLDOUT[2] or compare(*FAILURE[:2]) or
            compiled(False)("код;сумма\nA;0.10\nA;0.20","код;итог\nA;0.30") !=
            (((1,2),(1,),("repeat_left",)),)):
        raise ValueError("Regression in export comparison")
    try:
        compare("код;цена;штук\na;1;1","код;итог\nA;1")
    except ValueError:
        return {"repaired": True, "holdout_groups": len(HOLDOUT[2]), "refused": True}
    raise ValueError("Ambiguous identifier accepted")


def report(body):
    if not body:
        return HELP
    if body.casefold() == "demo":
        body = HOLDOUT[0]+"\n---\n"+HOLDOUT[1]
    try:
        left, right = body.replace("\r\n","\n").split("\n---\n")
        if len(body)>4096 or max(left.count("\n"),right.count("\n"))>30 or "\r" in body:
            raise ValueError("Oversize")
        compare = compiled(len(left.split("\n",1)[0].split(";")) == 3)
        groups = compare(left, right)
    except ValueError:
        return "Сверка отклонена. Проверь заголовки, коды, суммы и количество.\n"+HELP
    if not groups:
        return "Итоги совпадают. Пропусков и повторов нет."
    rows = ["Групп с расхождениями — "+str(len(groups))+". Строки без шапки, слева / справа."]
    def indices(numbers):
        return ",".join(map(str,numbers)) or "—"
    for a,b,flags in groups:
        rows.append(f"{indices(a)} / {indices(b)} · "+", ".join(LABELS[f] for f in flags))
    return "\n".join(rows)
