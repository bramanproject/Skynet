"""Bounded, local improvement. Old failures guide training, a fresh exam gates shadow use."""
from hashlib import sha256
import json
import re

from . import text_examples, text_lab as lab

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


# Fresh bilingual audit. Never used for fitting, topic selection or calibration.
AUDIT = {
    "content": ("план публикаций в блоге", "schedule channel posts for tomorrow"),
    "leads": ("разделить заявки между менеджерами", "route inbound sales leads"),
    "saas": ("веб калькулятор стоимости услуг", "custom quote calculator for repairs"),
    "prices": ("следить за изменением цен конкурентов", "track daily product prices"),
    "video": ("нарезать выпуск на клипы", "короткие ролики из записи лекции",
              "create short clips from streams", "turn webinar recordings into reels"),
    "hiring": ("скрининг резюме кандидатов", "schedule interviews for staff"),
    "tender": ("подбор извещений о закупках", "найти тендеры на перевозки",
               "send alerts for public tenders", "track procurement deadlines"),
    "cart": ("напоминание о брошенной покупке", "recover abandoned shopping carts"),
    "seo": ("создание посадочных страниц городов", "bulk landing pages for local stores"),
    "risk": ("контроль размера позиции", "estimate portfolio risk limits"),
    "": ("реставрация старых публикаций", "замена вертикальных направляющих",
         "сканирование резюме", "дизайн обложки подкаста", "проверка орфографии",
         "ремонт калькулятора", "реставрация корзин", "настройка уведомлений",
         "вычитка субтитров", "логотип для блога", "расшифровка собеседований",
         "база поставщиков мебели", "translate procurement guidelines",
         "illustrate a publishing manual", "restore old recordings", "repair calculator keys",
         "transcribe interviews", "style sheet for checkouts", "crop vertical photos",
         "design portfolio cover", "calendar artwork", "proofread subtitles",
         "translate recruitment brochure", "remove glare from product photos"),
}


class Supplement:
    def __init__(self,base,extra,targets):
        self.base,self.extra,self.targets = base,extra,targets
        self.centers = base.centers

    def _prediction(self, title, threshold):
        current = self.base.predict(title, threshold)
        if current:
            return self.base, current
        guess = self.extra.predict(title, threshold)
        return self.extra, guess if guess in self.targets else ""

    def predict(self, title, threshold):
        return self._prediction(title, threshold)[1]


class Corroborated(Supplement):
    """Only keep guesses supported by two distinct words in the winning model."""
    def predict(self, title, threshold):
        model, label = self._prediction(title, threshold)
        if not label:
            return ""
        center = model.centers[label]
        words = set(re.findall(r"[a-zа-я0-9]+", title[:450]))
        support = sum(any(g in center for g in lab.features(word, model.width))
                      for word in words)
        return label if support >= 2 else ""


# Domain verbs and task nouns from the definitions of the two supported services.
# Require evidence for the operation as well as a match to the topic.
ACTIONS = {
    "leads": r"qualif\w*|scor\w*|rout\w*|assign\w*|triag\w*|распредел\w*|раздел\w*|разда\w*|разобра\w*|квалифиц\w*|сортиров\w*|оцен\w*",
    "tender": r"track\w*|alert\w*|monitor\w*|digest\w*|deadline\w*|search\w*|find|подбор\w*|поиск\w*|уведом\w*|найти|отслеж\w*|оповещ\w*|дайджест\w*|срок\w*",
}


class OperationMatch(Corroborated):
    def predict(self,title,threshold):
        label = super().predict(title,threshold)
        if label in ACTIONS and not re.search(r"\b(?:"+ACTIONS[label]+r")\b", title[:450], re.I):
            return ""
        return label


# Calibration is distinct from the final challenge. No online data.
CALIBRATION = {
    "leads": ("route sales leads by district", "сортировка входящих заявок"),
    "tender": ("track new procurement bids", "поиск тендеров по региону"),
    "": ("sales team biographies", "procurement notices redesign", "буклет отдела продаж", "перевод тендерной документации"),
}
CHALLENGE = {
    "leads": ("assign crm prospects automatically", "score inbound leads by source",
              "распределить лиды по филиалам", "сортировка заявок между продавцами"),
    "tender": ("send weekly procurement alerts", "monitor public bid opportunities",
               "поиск закупок для подрядчика", "дайджест тендеров на ремонт"),
    "": ("sales team retreat", "edit public bid notices", "sales team handbook",
         "archive procurement notices", "government procurement glossary", "public tender illustrations",
         "официальный перевод извещений о закупках", "сайт отдела продаж", "вычитка заявок",
         "инструктаж менеджеров отдела продаж", "проверка сметы закупок", "дизайн формы для входящих лидов"),
}


def check_operations(current, threshold, rows, previous):
    variant = OperationMatch(current.base,current.extra,current.targets)
    tuning,challenge,audit,exam,validation = (tuple(lab.samples(split)) for split in
        (CALIBRATION,CHALLENGE,AUDIT,text_examples.EXAM,text_examples.VALIDATION))
    combined = previous+audit+tuning+challenge
    if len({t for _,t in combined})!=len(combined) or any(
            k and k not in ACTIONS for k,_ in tuning+challenge):
        return None
    if not compare(current,variant,threshold,tuning)[1]:
        return None
    for test in (validation,exam,audit,rows):
        if not compare(current,variant,threshold,test,allow_tie=True)[1]:
            return None
    summary, improved = compare(current,variant,threshold,challenge)
    return (variant,summary) if improved else None


def propose(base,report,train):
    errors = report["candidate"]["errors"]
    ranked = sorted((k for k in errors if k in LESSONS),key=lambda k:(-errors[k],k))
    targets = ranked[:2]
    if not targets:
        return base,targets
    rows = train+tuple(lab.samples({k:LESSONS[k] for k in targets}))
    return Supplement(base,lab.Classifier(rows,base.width),targets),targets


def compare(old,new,threshold,rows, *, allow_tie=False):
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
        safe &= b["missed"] <= a["missed"]
        scores[language] = dict(before=a,after=b)
    return scores, safe and (better or allow_tie)


def check_support(current, threshold, rows, previous):
    variant = Corroborated(current.base, current.extra, current.targets)
    validation = tuple(lab.samples(text_examples.VALIDATION))
    _, calibrated = compare(current, variant, threshold, validation)
    if not calibrated:
        return None
    # The remaining sets can veto the fixed rule, never select its parameters.
    audit = tuple(lab.samples(AUDIT))
    if (len({t for _, t in previous + audit}) != len(previous) + len(audit)
            or any(k and k not in LESSONS for k, _ in audit)):
        raise ValueError("Invalid support audit")
    exam = tuple(lab.samples(text_examples.EXAM))
    _, stable = compare(current, variant, threshold, exam, allow_tie=True)
    control, safe = compare(current, variant, threshold, rows, allow_tie=True)
    independent, improved = compare(current, variant, threshold, audit)
    if stable and safe and improved:
        return variant, control, independent
    return None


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
    if approved:
        try:
            checked = check_support(candidate, report["threshold"], rows, all_rows)
        except ValueError:
            checked = None
        trace["corroborated"] = bool(checked)
        if checked:
            candidate, control, independent = checked
            try:
                operation = check_operations(candidate, report["threshold"], rows, all_rows)
            except ValueError:
                operation = None
            if operation:
                candidate, trace["operation"] = operation
                control, _ = compare(checked[0], candidate, report["threshold"], rows, allow_tie=True)
                audit = tuple(lab.samples(AUDIT))
                independent, _ = compare(Supplement(candidate.base, candidate.extra, targets),
                                         candidate, report["threshold"], audit, allow_tie=True)
                digest = sha256(json.dumps([digest, ACTIONS, CALIBRATION, CHALLENGE],
                                           sort_keys=True).encode()).hexdigest()[:12]
            trace["audit"] = independent
            for lang, row in control.items():
                scores[lang]["after"] = row["after"]
            digest = sha256(json.dumps([digest, "two-words-v1", AUDIT, trace],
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
    if trace.get("corroborated"):
        lines.append("Совпадение по двум словам · отдельная проверка ложных срабатываний")
        for lang, row in trace["audit"].items():
            lines.append(f"{lang} · {row['before']['false']} → {row['after']['false']} "
                         f"из {row['after']['total']}, пропусков {row['after']['missed']}.")
    if trace.get("operation"):
        lines.append("Проверка действия и темы на новых учебных примерах")
        for lang,row in trace["operation"].items():
            lines.append(f"{lang} · ложных совпадений {row['before']['false']} → {row['after']['false']}, "
                         f"пропусков {row['after']['missed']}.")
    lines.append("Вариант принят для наблюдения." if trace["approved"] else "Оставлена прежняя версия.")
    return "\n".join(lines)
