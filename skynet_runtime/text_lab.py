"""Local supervised text experiment, with predictions isolated from business decisions."""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
import json
import logging
from math import log, sqrt
import re

from . import ideas, text_examples

LOG = logging.getLogger("skynet")
VERSION = "intent-v1"


def samples(split):
    for label, titles in split.items():
        for title in titles:
            yield label, " ".join(title.casefold().replace("ё","е").split())


def features(title, width):
    for word in re.findall(r"[a-zа-я0-9]+", title[:450]):
        token = "^"+word+"$"
        for i in range(len(token)-width+1):
            yield token[i:i+width]


def unit(weights):
    norm = sqrt(sum(x*x for x in weights.values())) or 1
    return {k:v/norm for k,v in weights.items()}


class Classifier:
    """Learn IDF and a normalized centroid per intent from labeled titles only."""
    def __init__(self, rows, width):
        self.width = width
        freq = Counter()
        for _,title in rows:
            freq.update(set(features(title,width)))
        self.idf = {k:1+log((1+len(rows))/(1+n)) for k,n in freq.items()}
        self.unknown = 1+log(1+len(rows))
        centers = {}
        for label,title in rows:
            centers.setdefault(label,Counter()).update(self.vector(title))
        self.centers = {k:unit(v) for k,v in centers.items()}

    def vector(self,title):
        return unit({k:self.idf.get(k,self.unknown) for k in features(title,self.width)})

    def predict(self,title,threshold):
        x = self.vector(title)
        scores = sorted(((sum(v*c.get(k,0) for k,v in x.items()),key)
                         for key,c in self.centers.items()),reverse=True)
        top,label = scores[0]
        return label if top>=threshold and top-scores[1][0]>=0.045 else ""


def rules(title):
    return tuple(k for k,p in ideas.PATTERNS.items() if p.search(title))


def score(rows, model=None, threshold=0):
    # Evaluate a proposed supplement to the current rules, never override a match.
    hits = false = missed = wrong = 0
    errors = Counter()
    for label,title in rows:
        matches = rules(title)
        guess = (matches[0] if matches else model.predict(title,threshold) if model else "")
        if guess==label:
            hits += 1
        else:
            false += int(not label)
            missed += int(not guess)
            wrong += int(bool(label and guess))
            errors[label or "other"] += 1
    return dict(total=len(rows),correct=hits,false=false,missed=missed,wrong=wrong,errors=dict(errors))


def choose(train,validation):
    candidates = []
    for width in (3,4,5):
        model = Classifier(train,width)
        for threshold in (.10,.15,.20,.25):
            metrics = score(validation,model,threshold)
            # Prefer fewer false positives, then higher coverage, then stricter cutoff.
            rank = (-metrics["false"]-metrics["wrong"],metrics["correct"],threshold,width)
            candidates.append((rank,model,threshold,metrics))
    return max(candidates,key=lambda c:c[0])[1:]


@lru_cache(maxsize=1)
def experiment():
    train,validation,exam = [tuple(samples(s)) for s in
                             (text_examples.TRAIN,text_examples.VALIDATION,text_examples.EXAM)]
    all_rows = train+validation+exam
    if (len({t for _,t in all_rows})!=len(all_rows)
            or {k for k,_ in train}!=set(ideas.CATALOG)
            or any(k and k not in ideas.CATALOG for k,_ in all_rows)):
        raise ValueError("Invalid corpus")
    model,threshold,calibration = choose(train,validation)
    baseline = score(exam)
    candidate = score(exam,model,threshold)
    allowed = (candidate["correct"]>baseline["correct"] and candidate["false"]<=baseline["false"]
               and candidate["wrong"]<=baseline["wrong"])
    digest = sha256(json.dumps([VERSION,train,validation,exam,model.width,threshold,
                               model.centers,model.idf,ideas.CATALOG],sort_keys=True,
                               ensure_ascii=False).encode()).hexdigest()[:12]
    report = dict(version=VERSION,digest=digest,train=len(train),validation=calibration,
                  width=model.width,threshold=threshold,baseline=baseline,candidate=candidate,shadow=allowed)
    from .improvement import run
    try:
        return run(model,report,train,all_rows)
    except Exception as exc:
        LOG.warning("Improvement rejected type=%s",type(exc).__name__)
        return model,dict(report,cycle_error=True)


class Snapshot(dict):
    """The normal signal triples remain unchanged, including on model failure."""
    def __init__(self,model,report):
        super().__init__()
        self.model = model
        self.report = report
        self.audit = {}

    def compare(self,key,title,labels):
        try:
            prediction = self.model.predict(title,self.report["threshold"]) if not labels else ""
            self.audit[key] = "rule" if labels else prediction or "abstain"
        except Exception as exc:
            LOG.warning("Text shadow failed type=%s",type(exc).__name__)

    def pack(self,reasons):
        return dict(digest=self.report["digest"],
                    rows=[[self[k][0],self[k][1],v] for k,v in self.audit.items()
                          if reasons.get(k)!="duplicate"])


def snapshot(store,settings):
    from . import workshop
    try:
        if not store.is_paused() and len(settings.telegram_allowed_user_ids)==1:
            owner, = settings.telegram_allowed_user_ids
            state = workshop.state(store,owner)
            if state.get("enabled") and state.get("text_lab",{}).get("shadow"):
                model,report = experiment()
                if report["shadow"] and report==state["text_lab"]:
                    return Snapshot(model,report)
    except Exception as exc:
        LOG.warning("Text shadow unavailable type=%s",type(exc).__name__)
    return {}


def live(store,settings,report,now):
    from .market import enabled
    stamp = int(now.timestamp())
    rows = {}
    for feed in enabled(settings):
        state = store.market_state(feed)
        audit = state.get("text_audit",{})
        if (state.get("status")!="ok" or state.get("blocked")
                or not 0<=stamp-state.get("success",0)<10800
                or audit.get("digest")!=report["digest"]):
            continue
        for uid,expiry,label in audit["rows"]:
            if expiry>stamp:
                rows.setdefault(uid,set()).add(label)
    counts = Counter(next(iter(v)) if len(v)==1 else "conflict" for v in rows.values())
    return dict(examined=len(rows),rule=counts["rule"],extra=sum(counts[k] for k in ideas.CATALOG),
                conflict=counts["conflict"])


def review(store,settings,previous,now):
    try:
        _,report = experiment()
        result = dict(text_lab=report,text_live=live(store,settings,report,now))
        if report!=previous.get("text_lab"):
            a,b = report["baseline"],report["candidate"]
            LOG.info("Text lab id=%s train=%d validation=%d exam=%d rules=%d combined=%d false=%d wrong=%d shadow=%s",
                     report["digest"],report["train"],report["validation"]["total"],a["total"],
                     a["correct"],b["correct"],b["false"],b["wrong"],report["shadow"])
            if report.get("cycle"):
                cycle = report["cycle"]
                for lang,row in cycle["scores"].items():
                    LOG.info("Improvement lang=%s before=%d after=%d total=%d false=%d approved=%s",
                             lang,row["before"]["correct"],row["after"]["correct"],row["after"]["total"],
                             row["after"]["false"],cycle["approved"])
        if result["text_live"]!=previous.get("text_live"):
            LOG.info("Text shadow examined=%d rule=%d extra=%d conflict=%d",
                     *[result["text_live"][k] for k in ("examined","rule","extra","conflict")])
        return result
    except Exception as exc:
        LOG.warning("Text lab unavailable type=%s",type(exc).__name__)
        return dict(text_lab={},text_live={})


def panel(store,settings,owner):
    from .workshop import state
    if type(owner) is not int or owner not in settings.telegram_allowed_user_ids:
        raise PermissionError
    data = state(store,owner)
    report = data.get("text_lab")
    if not data.get("enabled") or store.is_paused():
        return "Локальное обучение на паузе."
    if not report:
        return "Пока нет результатов локального обучения."
    a,b = report["baseline"],report["candidate"]
    errors = b["errors"]
    worst = max(errors.values(),default=0)
    gaps = ", ".join(ideas.CATALOG[k][0] if k in ideas.CATALOG else "прочее"
                     for k in sorted(errors) if errors[k]==worst)
    lines = [f"Классификатор заголовков · {report['digest']}. Собственная языковая модель пока не обучена.",
             f"Вымышленные примеры · обучение {report['train']}, настройка {report['validation']['total']}.",
             f"Контроль исходной версии · правила {a['correct']}/{a['total']}, вместе с моделью {b['correct']}/{b['total']}.",
             f"Ложных срабатываний {b['false']}, перепутанных тем {b['wrong']}, пропусков {b['missed']}."]
    if report.get("cycle"):
        from .improvement import summary
        lines.append(summary(report["cycle"]))
    elif report.get("cycle_error"):
        lines.append("Эксперимент недоступен. Сохранена прежняя версия.")
    elif gaps:
        lines.append(f"Больше всего ошибок — {gaps}. Следующий шаг — новые примеры и независимый контроль.")
    if report["shadow"]:
        row = data["text_live"]
        lines.append(f"Последняя сверка открытых карточек · проверено {row['examined']}, "
                     f"тем по правилам {row['rule']}, дополнительных предположений {row['extra']}. "
                     "Правильность на реальных заказах неизвестна.")
    else:
        lines.append("Контроль не пройден. Сверка на открытых карточках выключена.")
    return "\n".join(lines+["Отбор заказов не меняется."])
