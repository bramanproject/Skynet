"""Explicit private intake, separate from model messages, drafts and approvals."""
import re
import hashlib
from . import director_core, owner_cycle

COMMAND = re.compile(r"^(?:/dev\s+|разработка\s*:\s*)(.+)$", re.I|re.S)


PRIVATE = re.compile(r"^(?:/(?:dev|goal|decision|web|forget|memory)(?:\s|$)|разработка\s*:|запомни\b)",re.I)


def private(text):
    return isinstance(text,str) and bool(PRIVATE.match(text.strip()))


def submit(store, text, channel, request):
    match = COMMAND.fullmatch(text.strip())
    if not match:
        return None
    body = match[1].strip()
    from .web_dialogue import clean
    if not clean(body, 1800) or re.search(r"(?i)https?://|github_pat_|gh[pousr]_|парол|секрет",body):
        return "Напиши «Разработка: что нужно улучшить» без ссылок, контактов и секретов, до 1800 знаков."
    if store.is_paused():
        return "Очередь приостановлена. Поручение не принято."
    ticket = "dev-" + hashlib.sha256((channel+":"+str(request)).encode()).hexdigest()[:24]
    if not owner_cycle.put(store,ticket,"request","Разработка · "+ticket,body,channel):
        return "Закрытая карта недоступна. Поручение не принято."
    return (f"Поручение {ticket} в очереди отправки на закрытую карту. "
            "ChatGPT проверит его при разборе задач. Статус появится в «Отчётах». "
            "Доступы, платежи и действия от твоего имени требуют отдельного решения.")


def handoff(question, turns):
    if not re.search(r"(?i)(?:гпт|gpt|чат[уа]? гп|пром[п]?т)",question):
        return None
    recent = " ".join(p[0] for p in turns if isinstance(p,list) and len(p)==2
                      and isinstance(p[0],str) and len(p[0])<=2000)
    if not (re.search(r"(?i)автоном|самостоятельн|без моих",question+" "+recent)
            and re.search(r"(?i)инструкц|пром[п]?т|что (?:ему )?написать",question)):
        return None
    return ("Для продолжения работы по плану повторный промпт не нужен. "
            "Скайнет передаёт диагностику и поручения, а фоновые задачи ChatGPT проверяют GitHub. "
            "Для нового поручения напиши «Разработка: …» здесь или /dev в личном Telegram.\n\n"
            "Готовая инструкция для ChatGPT\n"
            "Сверь план, активную версию Railway, закрытую очередь и открытые PR Skynet. "
            "Выбери незавершённую задачу, воспроизведи проблему, подготовь отдельную правку с тестом. "
            "Проверь CI и независимо оцени изменения. Сверь установленный коммит и отчёт сервера. "
            "При повторном сбое измени подход. Продолжай другие направления без напоминаний. "
            "Для расходов, новых доступов, безопасности и внешних действий дождись решения владельца. "
            "Сообщи, что проверено, что установлено и что ещё заблокировано.")
