# Следующий исполняемый этап Skynet

## Уже сделано в 0.2.2 candidate

- Исправлена проверка целочисленности `owner_minutes`.
- Добавлен тест на дробные минуты владельца.
- Добавлен первый локальный модуль Tender Radar: чтение CSV-выгрузки, дедупликация, фильтр включающих/исключающих слов, ранжирование, Markdown-дайджест.
- Добавлены тесты и искусственный набор данных. Внешних вызовов и отправок нет.
- Добавлен первичный рыночный срез.

## Проверки

`python checkpoint.py verify`
`python -B -m unittest discover -v`
`python tender_radar.py tender_sample.csv --keywords "сервер,оборудование" --exclude "б/у" --out sample_digest.md`

## Следующие задачи исполнителя

1. Найти официальный открытый источник закупочных данных и допустимый способ доступа (API/выгрузка/RSS). Не использовать обход ограничений, авторизацию чужого аккаунта или скрейпинг вопреки правилам.
2. Сверить поля и форматы официального источника с CSV-схемой, сделать отдельный адаптер импорта и тестовые фикстуры.
3. Добавить сохранение уже обработанных ID и контроль обновлений/дублей в SQLite.
4. Добавить извлечение текста из документации и объяснимую оценку соответствия профилю поставщика. Не принимать юридические решения и не делать вывод «допущен» без человека.
5. Сделать Telegram-дайджест в режиме preview; подключать реального бота только после выдачи токена и согласования бюджета.
6. Проверить willingness-to-pay и нишу. Не строить полноценный SaaS до подтверждения платного пилота/предзаказа.

## Блокеры, которые нельзя решить одной языковой моделью

- Долговременное фоновое исполнение требует отдельного сервера/планировщика и доступа к нему.
- API модели требует отдельного API-аккаунта/ключа; ChatGPT Free/Plus подписка не является API-бюджетом.
- Получение денег требует юридически допустимого продавца и платёжного провайдера.
- Перед расходами нужен лимит бюджета. В исходной версии Skynet он был 0 ₽; новое согласие владельца оплачивать необходимые вещи не задаёт конкретный верхний предел.
- Условия работы с российскими закупками и платёжными сервисами зависят от страны и статуса продавца; не предполагать, что владелец может принимать рублёвые платежи как российское ИП/ООО.

## Статус

Это технический прототип на локальных данных. Не развёрнут, не подключён к источникам, не отправляет Telegram-сообщения, не имеет клиентов и не приносит выручку.

## Обновление 17.12.2026 — фактические подключения и данные

- GitHub подключён и доступен: видны три личных репозитория, но Skynet repo отсутствует. Текущий connector не показывает действия для создания нового репозитория; не использовать существующие проекты как замену.
- Railway авторизован, личное workspace существует, проектов нет. Не развёртывать и не покупать ничего без согласования.
- Предварительный кандидат источника: ГосПлан API v2 (посредник к данным ЕИС). Тестовый API заявлен бесплатным с лимитом 10 запросов/мин. Production по индексированной документации — 3 000 ₽/мес. Подробности и caveats в `SOURCE_RESEARCH_2026-12-17.md`.

## Ближайшие исполняемые шаги

1. Получить OpenAPI/Swagger схему 44-ФЗ и 223-ФЗ и выписать реальные пути, параметры, pagination, поля и ошибки.
2. Получить тестовый JSON через доступную сетевую среду. До этого не писать парсер на предположениях.
3. Сохранить fixture, реализовать адаптер и тесты на реальном payload.
4. Проверить прямые открытые данные ЕИС/FTP и правовые условия коммерческого использования.
5. Отдельно решить вопрос создания приватного GitHub-репозитория Skynet через поддерживаемый путь; не трогать существующие репозитории.
6. Не покупать API, не создавать платные сервисы Railway, не отправлять сообщения и не совершать внешние коммерческие действия без отдельного согласия.


## Обновление 17.12.2026 — технический спайк прямого ЕИС

Сделано: офлайн SOAP builder/parser в `eis_soap.py`, 4 unit-теста. Это ещё не полноценный коннектор.

Следующие действия исполнителя: получить и сверить официальный XSD и TEST XML-ответ; проверить домен `int.zakupki.gov.ru` и TLS-цепочку; добавить безопасный HTTP transport с ограничением частоты, повторами и скачиванием ZIP только с разрешённого host; распарсить реальные XML-документы в нормализованную схему Tender Radar; сохранить анонимизированные fixtures.

Действие владельца пока не обязательно. Когда потребуется реальный запрос к прямому сервису ЕИС, владельцу понадобится самостоятельно зарегистрировать получателя машиночитаемых данных в ЕИС через ЕСИА и хранить выданный токен локально в secret store. Токен не присылать в ChatGPT и не коммитить в Git. Альтернатива — сначала тестировать через неавторизованный тестовый контур ГосПлан API, если доступность endpoint и схема будут подтверждены.

## Обновление 17.12.2026 — переход к автономному runtime 0.3.0

Владелец потребовал убрать ручное управление через чат. Приоритетный этап теперь — не продолжать Tender Radar локально, а развернуть отдельный фоновой runtime.

Сделано в кандидате 0.3.0:
- SQLite queue/event log, worker, scheduler, authenticated task API, process supervisor.
- OpenAI-compatible model routing: DeepSeek Flash primary; optional GPT-6.3 Astra escalation.
- DeepSeek live web Search & Fetch API.
- Monthly spend cap defaults to $0; token usage and successful Search/Fetch calls are logged.
- Tool allowlist: file operations in workspace, fixed unittest command, web search/fetch; no arbitrary shell.
- Optional Telegram owner-only commands and notifications with pairing code.
- Dockerfile/Railway config; one service, persistent volume `/data`.
- 25 tests pass.

Railway project `Skynet` already created (project ID `c40d6961-9c52-47e8-a38d-6c2e5c4c2df5`, environment `6289470e-3ed0-4986-8c13-af0b38deef85`). No services, volumes, domains or paid resources created.

**Single immediate owner action:** create empty private GitHub repo `skynet` at https://github.com/new, then send only its URL. Executor will commit code through the connected GitHub integration. No manual upload required.

After repo exists: connect source to Railway, deploy one service, attach volume `/data`, run health/task smoke tests. Then owner adds DeepSeek API key in Railway Variables and confirms a monthly cap. OpenAI API key for Astra escalation and Telegram bot token can be added later. Do not send secrets in chat.

Suggested pilot cap is $15/month combined: approximately $5 Railway Hobby base plus up to $10 model/search API. This is a proposal only; no paid deployment or API call until owner explicitly approves a cap. Railway and provider billing dashboards must also have spending alerts/limits configured.

Do not mark autonomous until a deployed worker has completed a real queued task, survived restart with persistent data, and sent owner notification without ChatGPT interaction. Coding remains constrained to workspace file writes and fixed tests; isolated shell/build sandbox and git branch review are still future hardening tasks.
