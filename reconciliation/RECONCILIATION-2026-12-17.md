# SKYNET — сверка двух сборок 0.3.0
Дата: 17.12.2026

## Краткий вывод

В проекте действительно существовали две разные сборки с номером 0.3.0. Это не одна и та же версия. Загруженный владельцем архив — полноценный более ранний кандидат автономного runtime, заметно более функциональный, чем минимальный runtime, который позднее был создан непосредственно в текущем GitHub-репозитории.

Архив сохранён без изменения в `reconciliation/incoming/`, а его распакованная копия сохранена отдельно в `reconciliation/previous-0.3.0/`. Исходный ZIP не изменялся. Объединение в main пока НЕ выполнялось: сначала нужно устранить обнаруженные архитектурные и security-блокеры.

## 1. Проверка исходного ZIP

Файл: `reconciliation/incoming/SKYNET-0.3.0-autonomy-candidate.zip`

- Размер: 172,470 bytes.
- SHA-256: `4aa2c2a28ee9e6f4d031dea5b033741af6600029194daf6bb529db47399150c4`.
- ZIP CRC/integrity: OK.
- Внешний архив: 56 записей, включая каталоги.
- `RELEASE.json` заявляет 47 файлов.
- Все 47 SHA-256 из RELEASE manifest совпали с фактическим содержимым.
- Изолированный запуск unit-тестов в GitHub Actions: **25/25 passed**.
- Вложенный backup `snapshots/20261217T180545-22a1e4ca.zip`: 70,812 bytes; ZIP integrity OK; 33 записи, manifest содержит 32 файла. Полная сверка содержимого вложенного backup ещё не проводилась.

Результаты подтверждены GitHub Actions:
- Static ZIP inspection: https://github.com/bramanproject/Skynet/actions/runs/50133304470
- Manifest + 25 tests: https://github.com/bramanproject/Skynet/actions/runs/50133672156

## 2. Что содержит загруженная сборка 0.3.0

В дополнение к предыдущим модулям 0.2.x архив содержит папку `autonomy/`:

- `worker.py`: постоянный цикл worker, очередь задач, периодическая задача аудита проекта.
- `store.py`: SQLite tasks/events/settings/model_usage/schedules.
- `llm.py`: OpenAI-compatible Chat Completions, tool-calling loop, ограниченная эскалация.
- `tools.py`: allowlist list/read/write files, fixed unittest runner, web search/fetch, HTTPS fetch по allowlist.
- `telegram.py`: Telegram long polling, pairing code, команды /task, /status, /pause, /resume, /help.
- `api.py`: HTTP API для health и постановки задач с bearer token.
- `supervisor.py`: запускает API и worker как дочерние процессы.
- Dockerfile и railway.toml для одного сервиса, volume предполагается в `/data`.
- Сохранены устав, HANDOFF, CHANGELOG, NEXT_EXECUTION, CHAT_LOG, RND, OFFER, исследования и legacy-модули.

Модель по умолчанию в архиве: DeepSeek Flash как primary и GPT-6.3 Astra как optional escalation. Это расходится с более поздним решением владельца предпочитать OpenAI и использовать недорогой GPT-6 Luna как дешёвый платный fallback после бесплатного/детерминированного уровня. В текущем архивном коде нет полноценного free-model tier.

## 3. Сравнение с текущей GitHub-сборкой

Текущая ветка main также называла свой runtime версией 0.3.0, но это отдельная, более минимальная реализация.

| Возможность | Архивный 0.3.0 | Текущий main 0.3.0 |
|---|---|---|
| SQLite очередь и журнал | Да | Да |
| Фоновый worker | Да | Да |
| Планировщик | SQLite interval schedules | Ежедневный UTC job в памяти процесса |
| Модель | Primary + escalation + tool calls | Один OpenAI-compatible client |
| Веб-поиск | Есть адаптер DeepSeek Search/Fetch; реальный вызов ещё не подтверждён | Нет |
| Чтение/запись файлов агентом | Есть | Нет |
| Запуск тестов агентом | Есть фиксированная команда unittest | Нет |
| Telegram | Pairing code, first-owner binding | Numeric user ID allowlist |
| HTTP control API | Есть | Нет |
| Supervisor API + worker | Есть | Только worker |
| Тесты | 25/25 в изолированном архиве | 5/5 в текущем main CI |
| Деплой | Не выполнялся | Не выполнялся |

Текущий main CI изначально запускал unittest discovery из корня и находил 0 тестов. Исправлен workflow на `python -B -m unittest discover -s tests -v`; после исправления GitHub Actions подтвердил 5/5 passed:
https://github.com/bramanproject/Skynet/actions/runs/50133672182

## 4. Security и production-блокеры архивного runtime

Проверка кода выявила следующие вопросы, которые нужно исправить до deploy:

1. **Исполнение Python через тестовый runner.** Хотя произвольный shell tool отсутствует, агент может записать Python в тестовый файл, а затем вызвать `run_tests`; unittest выполнит этот код. Нужен изолированный sandbox с отдельными ограничениями либо запуск только доверенного набора тестов по immutable allowlist.
2. **Изменения workspace не гарантированно сохраняются.** Dockerfile копирует код в `/app/workspace`, а в документации volume монтируется в `/data`. Если volume не смонтирован на workspace и нет Git commit/backup workflow, изменения агента могут пропасть при пересоздании контейнера.
3. **HTTPS allowlist / redirects.** `fetch_url` проверяет исходный hostname и DNS IP, но стандартный urllib может последовать redirect на другой hostname. Нужна проверка каждого redirect и повторная DNS/IP-проверка.
4. **HTTP control API.** Нет верхнего ограничения Content-Length до чтения тела запроса; требуется лимит размера, timeout и более аккуратная обработка ошибок.
5. **Бюджет.** Локальный monthly cap — полезная защита, но оценка input tokens по длине JSON приблизительная, а локальный ledger не заменяет provider-side spending limits. Перед запуском нужны provider-side alerts/limits и проверка точности тарифа. Нулевой лимит по умолчанию блокирует платные вызовы.
6. **Telegram pairing.** Первый пользователь, знающий pairing code, может закрепить чат как owner. Для production предпочтительнее явный Telegram user ID allowlist или одноразовая привязка, которую владелец подтверждает отдельно.
7. **Провайдер веб-поиска.** Код содержит DeepSeek Search/Fetch endpoint, но фактический запрос и условия тарифа/доступности не проверялись. Не считать веб-поиск подключённым до smoke test.
8. **Модельная политика.** DeepSeek/Astra defaults заменить на конфигурируемый tier router: deterministic Python → проверенный free provider (если доступен) → GPT-6 Luna → Terra/Sol → Astra. Никакого скрытого fallback на платную модель.
9. **Восстановление задач.** Нет полноценной lease/recovery логики для задачи, прерванной в состоянии running; нужны task lease, retry policy и idempotency.
10. **Данные и коммерческие действия.** Внешние сообщения, продажи, платежи, bids и customer-facing действия остаются запрещёнными до отдельного согласования и проверки правового/платёжного контура.

## 5. Текущее состояние инфраструктуры

- GitHub private repo: `bramanproject/Skynet`; read/write интеграция подтверждена.
- Railway project `Skynet` существует, environment production; сервисов и deploy пока нет.
- Владелец одобрил общий верхний предел до **$15/month** суммарно для Railway + model API. Это общий лимит, а не разрешение потратить всю сумму автоматически. Предлагаемое распределение: до $5 Railway и до $10 API, но подлимиты должны быть настроены отдельно и не превышать общий потолок.
- API key, Telegram bot token, Railway Variables и volume пока не настроены.
- Никакой фоновый процесс ещё не запущен. Никакой выручки не получено и не подтверждено.

## 6. Решение по версиям

- Сохранить исходный загруженный ZIP как неизменяемый первоисточник.
- Сохранить распакованную копию в `reconciliation/previous-0.3.0/` для сравнения и восстановления.
- Не использовать один и тот же номер 0.3.0 для разных сборок.
- Текущий main и архивный 0.3.0 пока не сливать автоматически.
- Следующий интегрированный релиз назначить новой версией (предлагаемый номер: 0.4.0) после security fixes, model-routing changes, тестов и повторного manifest/integrity check.
- Перед merge сделать backup текущего main и отдельную рабочую ветку; сохранять все legacy-файлы, документы, базу и вложенный snapshot.

## 7. Следующая работа исполнителя

1. Сверить вложенный snapshot с предыдущим release manifest и установить точную базовую версию.
2. Сравнить все файлы архивного runtime с текущим main и составить список cherry-pick/merge без перезаписи.
3. Исправить security-блокеры выше и добавить тесты на redirects, request size, workspace persistence, task recovery, budget accounting и Telegram authorization.
4. Переработать model routing под решение владельца: deterministic first, free tier optional, GPT-6 Luna low-cost, Terra/Sol, Astra selective escalation.
5. Собрать отдельную тестовую ветку и прогнать все 25 legacy tests плюс runtime tests.
6. Только после этого подготовить Railway deployment plan и показать владельцу конкретные обязательные действия (API key и Telegram token вводятся им только в Railway Variables; секреты не присылать в чат).

## 8. Честный статус

Архив получен, ZIP и манифест проверены, 25 тестов прошли. Архив распакован в отдельную папку репозитория. Сверка архитектуры выполнена. **Merge не выполнен, production security не подтверждена, Railway не развёрнут, API/Telegram не подключены, автономная работа и доход не запущены.**
