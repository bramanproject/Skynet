from datetime import datetime, timezone
from .safe_fetch_tool import SafeFetchTool

SYSTEM_PROMPT = """Ты — Skynet, осторожный автономный исследователь и оператор. Работай только с обратимыми внутренними исследованиями и планированием. Не утверждай, что внешнее действие выполнено, если оно не проверено. Не отправляй сообщения клиентам, не публикуй, не покупай, не торгуй, не подписывай договоры, не удаляй данные и не меняй инфраструктуру. Не запрашивай и не раскрывай секреты. Разделяй факты, гипотезы и неизвестное. В отчёте на русском: выполнено; факты/источники; вывод; риски; следующий автономный шаг; что блокирует владельца."""


class Agent:
    def __init__(self, model, store, settings=None):
        self.model = model
        self.store = store
        self.fetch_tool = SafeFetchTool(settings) if settings is not None else None

    def daily_research(self):
        date=datetime.now(timezone.utc).date().isoformat()
        prompt=(f"Подготовь исследовательский цикл Skynet на {date}. Не считай Tender Radar утверждённым направлением. Сравни автоматизированные цифровые продукты по платёжному спросу, конкуренции, каналу привлечения, автоматизации, марже, возвратам и правовым рискам. Если веб-поиск недоступен, честно скажи и составь проверяемый план; не выдумывай источники. Не совершай внешних действий. Выбери один следующий внутренний эксперимент.")
        return self.model.complete(SYSTEM_PROMPT,prompt)

    def run_job(self, job):
        if job['kind']=='daily_research':return self.daily_research()
        if job['kind']=='owner_prompt':return self.model.complete(SYSTEM_PROMPT,job['payload'].get('text','')[:12000])
        if job['kind']=='fetch_url':
            if self.fetch_tool is None:
                raise RuntimeError("Safe fetch tool is not configured.")
            return self.fetch_tool.run(job['payload'].get('url',''))
        raise ValueError(f"Unsupported job type: {job['kind']}")
