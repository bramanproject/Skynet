"""Reproducible local comparisons. Only numeric features and fixed application labels."""
from datetime import datetime, timezone
from collections import Counter
from .market import enabled, eligible, shortlist

VERSION = 1
WARMUP = 8
MIN_TEST = 8
POLICIES = ("cache", "stop_all", "independent")


def _replay(mode, cases):
    missed = unsafe = exact = 0
    for now, states, expected in cases:
        cards = {}
        stop = mode == "stop_all" and not all(eligible(s,now) for s in states)
        for state in states:
            if not stop and (mode != "independent" or eligible(state,now)):
                cards.update(state["cards"])
        actual = {k for k,_ in shortlist({"cards":cards},1,now)}
        missed += len(expected - actual)
        unsafe += len(actual - expected)
        exact += actual == expected
    return dict(correct=exact,total=len(cases),missed=missed,unsafe=unsafe)


def _cases(seed, validation):
    now = datetime(2026,1,1,tzinfo=timezone.utc)
    stamp = int(now.timestamp())
    # Expected sets are specified independently of the production eligibility predicate.
    def source(key,status,age=300,blocked=False,expiry=3600):
        row = dict(at=stamp-age,expires=stamp+expiry,topics=["CRM"],rub=0,in_title=True)
        return dict(cards={key:row},status=status,blocked=blocked)
    good = source("a","ok",seed%5000)
    lost = source("b","blocked",blocked=True)
    other = source("c","ok")
    if not validation:
        return [(now,[good,lost],{"a"}),(now,[lost],set()),(now,[other,good],{"a","c"}),
                (now,[source("b","format"),other],{"c"})]
    cases = [(now,[source("b",status),other,good],{"a","c"})
             for status in ("unavailable","size","running","blocked",None)]
    return cases + [
        (now,[source("b","ok",blocked=True),good],{"a"}),
        (now,[source("b","ok",expiry=0),other],{"c"}),
        (now,[source("d","ok",age=172800),lost,good],{"a"}),
        (now,[source("d","ok",age=-1),lost],set()),
        (now,[good,other,source("b","ok")],{"a","b","c"}),
        (now,[],set())]


def compare(seed):
    train = _cases(seed,False)
    scores = {p:_replay(p,train) for p in POLICIES}
    winner = min(POLICIES,key=lambda p:(scores[p]["unsafe"],scores[p]["missed"],-scores[p]["correct"]))
    test = _cases(seed+1,True)
    baseline = _replay("cache",test)
    candidate = _replay(winner,test)
    passed = (candidate["correct"] == len(test) and candidate["unsafe"] == 0
              and candidate["missed"] == 0 and candidate["correct"] > baseline["correct"])
    return dict(version=VERSION,seed=seed,train=scores,choice=winner,baseline=baseline,
                candidate=candidate,passed=passed)


def features(feed,row):
    # No URL, text, amount or contact information.
    return [row["topics"][0],feed,int(bool(row["rub"])),int(bool(row["in_title"]))]


def predict(history, vector, rich):
    # Signed evidence with shrinkage. Zero counts default to a negative prediction.
    yes = Counter()
    total = Counter()
    for _,x,y in history:
        for i,feature in enumerate(x):
            if feature == vector[i]:
                total[i] += 1
                yes[i] += y
    if not rich:
        return 1 if yes[0]>0 else -1
    return 1 if sum(yes[i]/(total[i]+2) for i in range(len(vector)))>0 else -1


def evaluate(records):
    # All examples at the same second share the same training prefix.
    records = sorted(records,key=lambda r:r[0])
    history = []
    scores = [Counter(),Counter()]
    labels = Counter()
    for ts,vector,label in records:
        prefix = [r for r in history if r[0]<ts]
        if len(prefix)>=WARMUP:
            labels[label] += 1
            for rich,counts in enumerate(scores):
                answer = predict(prefix,vector,rich)
                counts["correct"] += int(answer == label)
                counts["false_positive"] += int(answer==1 and label==-1)
        history.append((ts,vector,label))
    total = sum(labels.values())
    ready = total>=MIN_TEST and min(labels[1],labels[-1])>=3
    better = (ready and scores[1]["correct"]>scores[0]["correct"]
              and scores[1]["false_positive"]<=scores[0]["false_positive"])
    return dict(examples=len(records),tested=total,base=scores[0]["correct"],trial=scores[1]["correct"],
                false_base=scores[0]["false_positive"],false_trial=scores[1]["false_positive"],
                ready=ready,better=better)


def samples_for(store,settings,owner):
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError("Owner required")
    return records_for({key: store.market_state(key) for key in enabled(settings)}, owner)


def records_for(states, owner):
    samples = {}
    for state in states.values():
        rows = state.get("examples",{}).get(str(owner),{})
        for entry in rows.values():
            record,fingerprint = entry[:3],entry[3]
            if fingerprint not in samples or samples[fingerprint][0]<record[0]:
                samples[fingerprint] = record
    return list(samples.values())


def feedback(store,settings,owner):
    return evaluate(samples_for(store,settings,owner))


def fingerprint(samples):
    import hashlib
    import json
    return hashlib.sha256(json.dumps([VERSION,sorted(samples)]).encode()).hexdigest()


def sales_order(snapshot, states, owner, selected):
    """Only reorder existing private drafts. Never promote a vacancy over a project."""
    report = snapshot.get("preferences", {}).get(str(owner), {})
    result = report.get("result", {})
    if not (result.get("ready") and result.get("better")):
        return selected
    history = records_for(states, owner)
    if report.get("digest") != fingerprint(history):
        return selected
    sources = {n: key for key, state in states.items() for n in state.get("latest", [])}
    pinned = {n for state in states.values()
              for n, (_, value) in state.get("votes", {}).get(str(owner), {}).items() if value > 0}

    def priority(pair):
        number, row = pair
        preference = predict(history, features(sources[number], row), True)
        return (number.startswith(("c", "h", "r")), number not in pinned, -preference)

    return sorted(selected, key=priority)


def refresh(store,settings,previous):
    """Re-evaluate only when the retained set changes. Keep private results out of shared history."""
    reports = {}
    for owner in settings.telegram_allowed_user_ids:
        samples = samples_for(store,settings,owner)
        if not samples:
            continue
        key = str(owner)
        digest = fingerprint(samples)
        cached = previous.get(key,{})
        if cached.get("digest") == digest:
            reports[key] = cached
        else:
            reports[key] = dict(digest=digest,result=evaluate(samples))
    return reports


def panel(store,settings,owner):
    result = feedback(store,settings,owner)
    state = store.learning_snapshot()
    lab = state.get("lab")
    lines = ["Лаборатория Skynet"]
    if lab and lab.get("error"):
        lines.append("Сбой учебного опыта. Результат не принят.")
    elif lab:
        old,new = lab["baseline"],lab["candidate"]
        lines.extend([f"Учебные сбои источников · {state['day']} UTC",
            f"Сравнил {len(lab['train'])} подхода. На отдельных примерах верных подборок было "
            f"{old['correct']}/{old['total']}, стало {new['correct']}/{new['total']}.",
            f"Лишних карточек {old['unsafe']} → {new['unsafe']}. Пропущено подходящих {new['missed']}.",
            "Проверка пройдена." if lab["passed"] else "Улучшение не подтверждено.",
            "Доступ к сайтам этот опыт не восстанавливает. /access"])
    else:
        lines.append("Ожидается первый опыт с источниками.")
    lines.append(f"Твои оценки · {result['examples']}. Проверено прогнозов по прошлым оценкам · {result['tested']}.")
    if result["tested"]:
        lines.append(f"Угадано по теме · {result['base']}, с учётом других признаков · {result['trial']}. "
                     f"Ошибочных рекомендаций · {result['false_base']} и {result['false_trial']}.")
    if not result["ready"]:
        lines.append("Для вывода нужны 8 начальных оценок и минимум 8 следующих, среди них от 3 плюсов и 3 минусов.")
    elif result["better"]:
        lines.append("Новый способ точнее на этих оценках. После обновления лаборатории он сортирует готовые черновики /sales.")
    else:
        lines.append("Преимущество нового способа не подтверждено.")
    lines.append("Пример оценки — /work 123 + или /work 123 -. Сброс — /work 123 0. Состав подборки и порядок /work не меняются.")
    return "\n".join(lines)
