"""Original synthetic titles written for this repository. No customer or feed data.

Split before fitting. Each key maps to an intent, empty string means abstain.
Never move a failed exam item into training while retaining the same exam.
"""

TRAIN = {
    "content": (
        "schedule posts across social networks", "content calendar and publishing pipeline",
        "automate posts for our channel", "планировщик публикаций в соцсети",
        "готовить посты для канала", "автоматизация контента в блоге"),
    "leads": (
        "route new leads to sales reps", "qualify inbound enquiries in crm",
        "lead scoring for sales team", "сортировка заявок в отделе продаж",
        "распределение лидов между менеджерами", "оценка заявок из формы"),
    "saas": (
        "online quote calculator for clients", "build a micro saas estimator",
        "web calculator for custom orders", "сервис расчета стоимости доставки",
        "веб калькулятор для сайта", "прототип микросервиса расчета тарифов"),
    "prices": (
        "track competitor pricing", "alert on price drops", "monitor product prices daily",
        "следить за ценами конкурентов", "уведомления о снижении цены", "отследить изменение цен товаров"),
    "video": (
        "turn podcasts into short clips", "edit vertical videos for reels", "create shorts with subtitles",
        "нарезать подкаст на короткие клипы", "смонтировать вертикальные ролики", "субтитры для коротких видео"),
    "hiring": (
        "schedule interviews with applicants", "candidate screening assistant", "recruitment workflow for hiring",
        "подбор кандидатов по резюме", "назначение собеседований", "помощник рекрутера для отбора соискателей"),
    "tender": (
        "track procurement notices", "alert for new tenders", "monitor public bid deadlines",
        "поиск закупок по отрасли", "уведомления о новых тендерах", "следить за сроками торгов госзакупок"),
    "cart": (
        "recover abandoned checkouts", "remind shoppers of unfinished carts", "cart recovery workflow",
        "возврат клиентов с неоплаченными корзинами", "напоминание о незавершенной покупке", "восстановление брошенных корзин"),
    "seo": (
        "generate city landing pages at scale", "programmatic seo directory", "bulk creation of local seo pages",
        "генератор посадочных страниц по городам", "массовое создание сео страниц", "программный seo каталог"),
    "risk": (
        "trade position size calculator", "portfolio risk limits", "risk per trade dashboard",
        "расчет размера позиции", "лимиты риска на сделку", "контроль риска портфеля"),
}

VALIDATION = {
    "content": ("publish weekly social posts", "расписание публикаций блога"),
    "leads": ("inbound lead scoring", "распределить заявки менеджерам"),
    "saas": ("web quote estimator", "калькулятор стоимости заказа"),
    "prices": ("competitor price alerts", "сравнение цен конкурентов"),
    "video": ("cut podcast into clips", "вертикальное видео с субтитрами"),
    "hiring": ("recruitment bot for interviews", "разбор резюме кандидатов"),
    "tender": ("new tender alerts", "сроки подачи на тендеры"),
    "cart": ("recover unfinished checkouts", "напоминания о забытой корзине"),
    "seo": ("generate local landing pages", "автогенерация страниц городов"),
    "risk": ("trading risk limits", "оценить риск сделки"),
    "": ("paint a landscape", "ремонт офиса", "social research assistant", "заказать визитки",
         "sales training", "написать диплом", "file recovery", "доставка цветов",
         "landing page design", "сетевое оборудование"),
}

EXAM = {
    "content": ("content automation for newsletter", "queue posts for social platforms",
                "автопостинг в канал", "составить календарь публикаций"),
    "leads": ("lead routing integration", "score incoming leads before sales calls",
              "квалификация заявок с сайта", "разобрать заявки отдела продаж"),
    "saas": ("micro-saas for design studios", "shipping quote calculator widget",
             "онлайн-калькулятор аренды", "собрать сервис расчета тарифов"),
    "prices": ("price monitoring tool", "watch for retail price drops",
               "мониторинг цен магазинов", "отслеживание цен на товары конкурентов"),
    "video": ("short-form video editing", "extract highlights from podcasts as clips",
              "монтаж reels для школы", "сделать серию вертикальных роликов"),
    "hiring": ("interview scheduling system", "screen applicants for engineering roles",
               "бот для подбора персонала", "автоматизировать запись на собеседования"),
    "tender": ("rfp automation assistant", "daily procurement digest",
               "мониторинг закупок региона", "оповещать о государственных тендерах"),
    "cart": ("abandoned cart sequence", "win back shoppers with incomplete checkouts",
             "возврат брошенных корзин", "письма о незавершенных покупках"),
    "seo": ("programmatic seo for agencies", "city based landing page generator",
            "программное seo для справочника", "создавать посадочные страницы районов"),
    "risk": ("position sizing dashboard", "visualise portfolio exposure and risk",
             "размер позиции для стратегии", "контролировать лимит риска в портфеле"),
    "": ("repaint office walls", "crm user permissions", "family photo book", "edit a documentary",
         "shopping cart icon design", "sales contract review", "разработать логотип", "ремонт кассы",
         "найти опечатки в тексте", "обновить каталог мебели", "сверка накладных", "интервью с музыкантом",
         "техническая поддержка сайта", "check social links", "fix checkout button", "обложка подкаста",
         "поиск водителя", "install analytics", "архитектурный проект", "pricing page styles"),
}
