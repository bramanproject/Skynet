# SKYNET — HANDOFF 0.3.0 — 17.12.2026

## Цель владельца
Построить автономную систему, которая самостоятельно исследует и выполняет обратимую работу, ведёт историю, управляет задачами и сообщает о результатах через Telegram. Минимизировать участие владельца; не перекладывать на него выбор ниши и ежедневную рутину. Доходные цели — ориентиры, не прогнозы. Музыкальный проект сейчас отложен.

## Подтверждённое состояние
- Частный GitHub repo: `bramanproject/Skynet`; GitHub integration имеет read/write.
- Исходная проверенная база: Library ZIP `SKYNET-0.2.4-research-update.zip`; локально подтверждены 16/16 тестов на распакованном архиве после добавления runtime.
- В репозитории созданы файлы 0.3.0 runtime: `skynet_runtime/`, `tests/test_runtime.py`, Dockerfile, railway.toml, .env.example, README_RUNTIME.md, requirements.txt, .gitignore.
- В репозитории создан начальный README.md; дальнейшие документы и legacy-модули переносятся отдельными коммитами.
- В Railway на момент последней проверки проектов не было. Проект не развёрнут.
- API и Telegram не подключены. Нет API key, Telegram bot token и allowlist. Никаких секретов в Git не помещать.
- Внешний бюджет не утверждён. До явного одобрения не создавать платные ресурсы и не включать API.
- Версия 0.3.0 — локальный кандидат/runtime foundation, не production.

## Архитектура MVP
SQLite job queue + event/usage ledger; daily UTC scheduler; OpenAI-compatible Chat Completions client; daily call and estimated-spend guards; Telegram long polling with numeric user allowlist; owner commands /status, /pause, /resume, /run. Docker deployment.

## Модель
GPT — предпочтительный основной интеллектуальный провайдер, если выбранная модель доступна в API аккаунте. ChatGPT Free/Plus subscription does not provide API credits. API key and billing are separate. Model name and base URL configurable. Не предполагать, что модель из интерфейса доступна в API. Дешёвую модель можно использовать только для массовых простых задач после тестов качества и экономики. В runtime daily budget defaults to zero.

## Безопасность/ограничения
Нет произвольного shell execution, customer outreach, публикаций, покупок, платежей, торговли или инфраструктурных изменений. Нет web-search integration, автоматического offsite backup/restore, полноценного health endpoint или доказанной коммерческой воронки. Cost estimate зависит от вручную заданных тарифов. Нужны sandbox, audit, backup restore test, retry/idempotency and human approval gates before expanding permissions.

## Обязательный режим
После каждого существенного этапа обновлять HANDOFF, CHAT_LOG, CHANGELOG, NEXT_EXECUTION и выпускной архив/backup. Не заявлять, что действие выполнено без read-back. Различать написано, протестировано, задеплоено, подключено, запущено, получен заказ, получена оплата и чистая прибыль.

## Следующие шаги
1. Получить явный месячный предел расходов на Railway + API; сейчас лимит не согласован.
2. Создать Railway project/service только после согласования расходов; подключить private GitHub repo.
3. Подключить persistent volume /data; задать SKYNET_DB_PATH=/data/skynet.sqlite3.
4. В Railway Variables добавить API key, подтверждённую API-модель, тарифы, лимит и Telegram bot token/owner ID. Секреты не отправлять в чат.
5. Развернуть, подтвердить SUCCESS, проверить persistence после restart, Telegram allowlist, pause/resume, дневной job и бюджетные блокировки.
6. Добавить offsite backup/restore, web research connector, monitoring/alerts; только затем расширять автономные возможности.
