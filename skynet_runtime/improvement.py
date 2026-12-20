"""Bounded, local improvement. Old failures guide training, a fresh exam gates shadow use."""
from hashlib import sha256
import json
import re

from . import text_lab as lab

# Original, synthetic supplementary lessons. The scheduler chooses topics from
# measured errors, never from incoming titles, ratings or model predictions.
LESSONS = {
    "content": ("редакционный календарь постов", "plan weekly publishing schedule"),
    "leads": ("направлять обращения покупателей продавцам", "assign prospects to salespeople"),
    "saas": ("онлайн расчет цены услуг", "custom cost estimator"),
    "prices": ("сравнивать стоимость у конкурентов", "compare prices across retailers"),
    "video": ("подготовить вертикальный монтаж из длинного интервью", "нарезка подкаста для клипов",
              "repurpose long recordings into vertical clips", "extract highlights from webinars for shorts"),
    "hiring": ("записать соискателей на интервью", "book interviews for candidates"),
    "tender": ("отслеживание извещений о закупках", "оповещения о конкурсах поставщиков",
               "public procurement opportunities digest", "government contract alerts for suppliers"),
    "cart": ("вернуть покупателя к оформлению заказа", "recover incomplete purchases"),
    "seo": ("шаблонные страницы по регионам", "create location pages automatically"),
    "risk": ("риск на торговую операцию", "assess trading exposure"),
}

# Never use these rows to fit, select topics, or tune cutoffs.
CONTROL = {
    "content": ("календарь постов бренда", "automate weekly publishing of posts"),
    "leads": ("раздать лиды по менеджерам", "assign sales prospects by territory"),
    "saas": ("расчет стоимости монтажа на сайте", "online project cost estimator"),
    "prices": ("сравнить цены в интернет магазинах", "compare competitor prices by region"),
    "video": ("монтаж вертикальных клипов из лекции", "подкасты в короткие вертикальные видео",
              "вырезать лучшие моменты для клипов", "repurpose training recordings into clips",
              "extract webinar highlights for reels", "make shorts from long interviews"),
    "hiring": ("календарь собеседований для соискателей", "book interviews with applicants"),
    "tender": ("дайджест извещений о закупках", "найти конкурсы для поставщиков",
               "подбор объявлений о государственных закупках", "weekly public procurement digest",
               "supplier alerts on government contracts", "track upcoming tenders in construction"),
    "cart": ("вернуть покупателей с незавершенной покупкой", "recover incomplete purchases on mobile"),
    "seo": ("шаблонные страницы для сети филиалов", "build local seo pages for cities"),
    "risk": ("лимит риска на портфель", "monitor exposure per trade"),
    "": ("монтаж сантехники", "перевести интервью", "ремонт вертикальных жалюзи",
         "закупка офисных кресел", "конкурс детских рисунков", "обработка звука подкаста",
         "обложка для видео", "дизайн настенного календаря", "кнопка корзины",
         "презентация отдела продаж", "проверка счета поставщика", "восстановление файлов",
         "book cover design", "record a podcast intro", "proofread public notices",
         "audio recording cleanup", "review supplier contract", "government policy translation",
         "interview transcription", "cart icon redesign", "pricing page layout",
         "sales team coaching", "edit video thumbnail", "file recovery service"),
}


class Supplement:
    def __init__(self,base,extra,targets):
        self.base,self.extra,self.targets = base,extra,targets
        self.centers = base.centers

    def predict(self,title,threshold):
        current = self.base.predict(title,threshold)
        if current:
            return current
        guess = self.extra.predict(title,threshold)
        return guess if guess in self.targets else ""


def propose(base,report,train):
    errors = report["candidate"]["errors"]
    ranked = sorted((k for k in errors if k in LESSONS),key=lambda k:(-errors[k],k))
    targets = ranked[:2]
    if not targets:
        return base,targets
    rows = train+tuple(lab.samples({k:LESSONS[k] for k in targets}))
    return Supplement(base,lab.Classifier(rows,base.width),targets),targets


def compare(old,new,threshold,rows):
    scores = {}
    better = False
    safe = True
    for language in ("ru","en"):
        group = [r for r in rows if bool(re.search("[а-я]",r[1]))==(language=="ru")]
        if not any(k for k,_ in group) or not any(not k for k,_ in group):
            raise ValueError("Missing language controls")
        a,b = (lab.score(group,m,threshold) for m in (old,new))
        better |= b["correct"]>a["correct"]
        safe &= (b["correct"]>=a["correct"] and b["wrong"]<=a["wrong"] and b["false"]<=a["false"])
        scores[language] = dict(before=a,after=b)
    return scores,safe and better


def run(base,report,train,previous):
    if not report["shadow"]:
        return base,report
    candidate,targets = propose(base,report,train)
    if not targets:
        return base,report
    rows = tuple(lab.samples(CONTROL))
    all_rows = previous+tuple(lab.samples(LESSONS))+rows
    if len({t for _,t in all_rows})!=len(all_rows) or any(k and k not in LESSONS for k,_ in rows):
        raise ValueError("Invalid independent control")
    scores,approved = compare(base,candidate,report["threshold"],rows)
    trace = dict(targets=targets,scores=scores,approved=approved,
                 added=sum(len(LESSONS[k]) for k in targets))
    digest = sha256(json.dumps([report["digest"],candidate.extra.centers,rows,trace],
                                sort_keys=True).encode()).hexdigest()[:12]
    return (candidate if approved else base),dict(report,cycle=trace,digest=digest if approved else report["digest"])


def summary(trace):
    from .ideas import CATALOG
    topics = ", ".join(CATALOG[k][0] for k in trace["targets"])
    lines = [f"Самопроверка · {topics}. Добавлено учебных примеров — {trace['added']}."]
    for lang,label in (("ru","Русский"),("en","Английский")):
        row = trace["scores"][lang]
        a,b = row["before"],row["after"]
        lines.append(f"{label} · верно {a['correct']} → {b['correct']} из {a['total']}, "
                     f"ложных совпадений {a['false']} → {b['false']}.")
    lines.append("Вариант принят для наблюдения." if trace["approved"] else "Оставлена прежняя версия.")
    return "\n".join(lines)
