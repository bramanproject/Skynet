# SKYNET — HANDOFF — 17.12.2026

## Воля владельца
Построить автономную систему, которая самостоятельно исследует, разрабатывает и выполняет обратимую работу, ведёт постоянную историю и сообщает о результатах через Telegram. Минимизировать участие владельца; не перекладывать на него выбор ниши и ежедневную рутину. Доходные цели — ориентиры, не прогнозы. Музыкальный проект отложен.

Владелец требует, чтобы исполнитель сам продолжал техническую работу, не заканчивал ответ обещанием вместо результата и просил только действительно блокирующие действия. Объяснять интерфейсы простым языком, по одному действию; не заваливать владельца списками задач и техническими вопросами.

## Последние изменения в ветке security-hardening-current (18.12.2026)
- Добавлено восстановление задач, оставшихся в `running` после падения worker: после консервативного двухчасового lease они возвращаются в очередь; захват задачи выполняется атомарно через SQLite `BEGIN IMMEDIATE`.
- Добавлен регрессионный тест восстановления зависшей задачи.
- Путь БД по умолчанию изменён на `/data/skynet.sqlite3`; Dockerfile создаёт `/data`. Для реальной сохранности Railway всё равно должен смонтировать persistent volume в `/data`.
- Изменения записаны в отдельную ветку; CI для этих новых коммитов пока не подтверждён. Deploy не выполнялся.

## Текущее подтверждённое состояние
- Частный GitHub repo: `bramanproject/Skynet`; read/write интеграция подтверждена.
- В Railway существует проект `Skynet`, production environment, project ID `c40d6961-9c52-47e8-a38d-6c2e5c4c2df5`; сервисов, volumes и deploy пока нет.
- Владелец одобрил общий месячный потолок до **$15 USD суммарно** для Railway + model API. Предлагаемое распределение $5 Railway / $10 API — предложение, а не отдельные утверждённые подлимиты. Не расходовать бюджет автоматически; настроить provider-side spending limits/alerts.
- Нет API keys, Telegram bot token, Railway Variables или запущенного сервиса. Секреты не помещать в чат и Git.
- Проект не развёрнут, не подключён к модели/Telegram, фоновой автономной работы и подтверждённой выручки нет.

## Важное расхождение версий
В репозитории обнаружены две разные сборки, обе ранее назывались 0.3.0. Не считать их одной версией и не перезаписывать файлы вслепую.

1. Текущий main runtime: `skynet_runtime/`, SQLite jobs/events/usage, daily UTC scheduler, один OpenAI-compatible client, Telegram numeric allowlist. GitHub Actions: **5/5 tests passed** после исправления test discovery.
2. Загруженный владельцем архив `reconciliation/incoming/SKYNET-0.3.0-autonomy-candidate.zip`: полноценнее — worker, SQLite task/event/schedule store, model router/tool loop, файловые инструменты, фиксированный unittest runner, web search/fetch, HTTP control API, supervisor, Telegram pairing. ZIP integrity OK; SHA-256 `4aa2c2a28ee9e6f4d031dea5b033741af6600029194daf6bb529db47399150c4`; 47/47 manifest hashes совпали; **25/25 tests passed** в изолированном GitHub Actions runner.
3. Оригинальный ZIP сохранён без изменений в `reconciliation/incoming/`. Распакованная копия сохранена отдельно в `reconciliation/previous-0.3.0/`. Отчёт сверки: `reconciliation/RECONCILIATION-2026-12-17.md`.

Не использовать номер 0.3.0 для обеих сборок. Следующий объединённый выпуск должен получить новый номер (предлагается 0.4.0) после security fixes и интеграционных тестов.

## Архитектурное направление
Сохранить полезные функции архивного runtime, но не копировать его без hardening. Целевая маршрутизация:
1. deterministic Python для расчётов, парсинга, проверок, очереди, расписания и шаблонов;
2. optional free inference только после проверки качества, условий данных и доступности;
3. GPT-6 Luna как недорогой платный fallback;
4. Terra/Sol для средних задач;
5. Astra только для сложных задач/независимого review.
Никакого скрытого fallback на платную модель. Подписка ChatGPT не является бесплатным API endpoint; API billing отдельно.

## Security-блокеры до deploy
- В архивном runtime агент может записать Python в тестовый файл, а затем вызвать unittest runner; это путь к исполнению недоверенного кода, несмотря на отсутствие shell tool. Нужен изолированный sandbox/allowlist доверенных тестов.
- Агент пишет в `/app/workspace`, но persistent volume планируется в `/data`; без отдельного постоянного workspace или Git branch/commit изменения могут пропасть при redeploy.
- `fetch_url` проверяет исходный host, но redirects могут уйти на другой host; проверить каждый redirect и DNS/IP.
- HTTP API должен ограничивать Content-Length до чтения тела.
- Локальный budget ledger не заменяет provider-side limits; модельные estimates и pricing требуют проверки.
- Telegram pairing первого пользователя слабее явного owner user ID allowlist.
- DeepSeek Search/Fetch endpoint в архиве не прошёл реальный smoke test.
- Нужны task lease/recovery/idempotency и проверка persistence/backup restore.

Полная техническая сверка и все findings: `reconciliation/RECONCILIATION-2026-12-17.md`.

## Обязательный режим передачи
После каждого существенного этапа обновлять HANDOFF, CHAT_LOG, CHANGELOG, NEXT_EXECUTION и backup. Не утверждать выполнение без read-back. Различать: написано, протестировано, задеплоено, подключено, запущено, получен заказ, получена оплата и чистая прибыль. Обычный ChatGPT чат не работает в фоне между сообщениями; непрерывность появится только после запуска отдельного runtime.

## Следующая работа исполнителя
1. Сверить вложенный backup из старого архива с его manifest и установить базовую версию.
2. Уже создана отдельная ветка `reconcile/0.4.0-security-hardening-current`; выполнять дальнейшую интеграцию и исправления там, не перезаписывая main.
3. Устранить security-блокеры, добавить регрессионные тесты, заменить DeepSeek/Astra defaults на согласованную model routing policy.
4. Прогнать архивные 25 tests и тесты текущего runtime плюс новые integration/security tests.
5. Только затем подготовить Railway deployment; не создавать платные ресурсы до настройки ограничений расходов.
6. Позже владельцу потребуется добавить секреты только в Railway Variables и создать Telegram bot; секреты не присылать в ChatGPT.
