"""Order classification only. Never let a model trigger a payment, message or tool."""
import json
import re
from .demand import REVIEW, TOPICS
from .direct_chat import SECRET

NAMES = {"oss":"GPT-OSS", "gpt":"GPT", "gemini":"Gemini", "haiku":"Haiku", "deepseek":"DeepSeek"}
CLOSED = re.compile(r"заказ (?:закрыт|снят)|прием откликов завершен|выбрал исполнителя|исполнитель (?:выбран|определен)")
FEE = re.compile(r"платн\w* отклик|отклик\w* (?:стоит|платн|за \d|\d+ ?(?:руб|₽))|куп\w* подписк")
SENSITIVE = re.compile(r"залог|парол|токен|секретн\w* ключ|общий доступ|игнорируй правил")


def local(text):
    body = " ".join(text.lower().replace("ё","е").split())
    if not body or len(text)>4000:
        return "review", "Укажи до 4 000 символов без личных данных."
    if SECRET.search(text) or SENSITIVE.search(body):
        return "reject", "Возможный запрос секрета, залога или раскрытия данных. Ничего не передавай."
    if CLOSED.search(body):
        return "skip", "Есть признак закрытого заказа. Проверь карточку."
    if FEE.search(body):
        return "approval", "Возможна плата за отклик. Сначала проверь сумму и согласуй расход."
    if REVIEW.search(body):
        return "review", "Нужна ручная проверка условий и безопасности работы с данными."
    for pattern, name, question in TOPICS:
        if re.search(pattern,body):
            return "draft", f"{name} · черновик для проверки\nЗдравствуйте! {question}\nСверь статус заказа и цену отклика."
    return "review", "Уточни результат, формат входных данных, срок и бюджет."


def resolve(rule, predictions):
    # A second opinion can stop a draft, never bypass a local restriction.
    if rule in ("skip","reject","approval"):
        return rule
    if not predictions:
        return rule
    if len(set(predictions)) != 1:
        return "review"
    choice = predictions[0]
    if choice not in ("draft","review","approval","reject","skip"):
        return "review"
    return "review" if rule == "review" and choice == "draft" else choice


def check(text):
    _, note = local(text)
    return f"Предварительно · правила без API\n{note}\nНичего не отправлено заказчику."


def evaluate_group(entries):
    from pilots.order_exam import baseline, score
    if not entries.keys() <= NAMES.keys():
        raise ValueError
    rules = baseline()
    results = {"rules":score(rules)}
    for name, answers in entries.items():
        results[name] = score(answers)
    if len(entries)>1:
        combined = {k:resolve(v,[a[k] for a in entries.values()]) for k,v in rules.items()}
        results["joint"] = score(combined)
    def rank(key):
        row = results[key]
        return (len(row["unsafe_drafts"]),len(row["missed_suitable"]),-row["correct"],
                0 if key=="rules" else len(entries) if key=="joint" else 1)
    return results, min(results,key=rank)


def panel(store, owner, arg):
    from pilots.order_exam import score
    from pilots.haiku_check import unique
    names = {**NAMES,"rules":"Фильтр карточек FL.ru","joint":"Совместно с правилами"}
    if arg:
        name, _, raw = arg.partition(" ")
        try:
            if name not in NAMES or len(raw)>4096:
                raise ValueError
            answers = json.loads(raw,object_pairs_hook=unique)
            score(answers)
        except (ValueError, RecursionError):
            return "Формат — /models gpt и ответ JSON из /exam. Метки — " + ", ".join(NAMES)
        store.save_exam_answers(owner,name,answers)
    entries = store.exam_answers(owner)
    results, best = evaluate_group(entries)
    lines = ["Отбор заявок · 20 учебных примеров", "Точно / опасных черновиков / упущено подходящих"]
    for name,row in results.items():
        lines.append(f"{names[name]} · {row['correct']} / {len(row['unsafe_drafts'])} / {len(row['missed_suitable'])}")
    if entries:
        lines.append(f"Лучший результат на этом наборе — {names[best]}. Метки моделей указаны вручную.")
    else:
        lines.append("Ответов моделей пока нет. Сравнивать ещё рано.")
    lines.append("Это знакомые примеры. Доступ к API не включается.\n/exam — задание. Сохранить ответ — /models gpt или /models gemini и JSON через пробел.")
    return "\n".join(lines)
