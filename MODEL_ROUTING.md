# Управление разработкой · 24 декабря 2026

В режиме `main` с `SKYNET_SELF_BUILD=v1` команды для разработки правил и выбора проверок из рабочего плана выдаёт только GPT-6.3 Astra через Responses API. Старые правила маршрутизации ниже относятся к истории и другим процессам. Личный диалог и разбор входящих материалов работают отдельно. Они не дают разрешения на разработку.

- Для задач в работе сервер проверяет зависимости, доступность исходных данных и уже выполненные проверки. Astra получает только список доступных операций в порядке приоритета и выбирает один шаг или ожидание. Варианты охватывают очередь, черновики предложений, учебную поставку и синхронизацию видео.
- Для CRM и таблиц Astra задаёт способ построения правил и контрольный пример. Локальный алгоритм строит программу, отдельный запрос с анонимными результатами проверяет её на выбранном случае. Проверка всех 16 сочетаний, контроль ошибки и испытание на учебном CSV обязательны.
- При отказе API нет передачи команд другой модели. Уже проверенные правила предыдущего выпуска доступны только для чтения. После смены ключа и нового развёртывания можно повторить отклонённый запрос. При неизвестном результате платный запрос не повторяется автоматически.
- Пауза, разрешение на разработку, свежесть плана, версия сервера, доступные действия и бюджет проверяются независимо от модели. Произвольный код, переписка, публикация, платежи и доступ к репозиторию в набор команд не входят.

## История политики от 17 декабря 2026


## 21 декабря · Приоритет автономной разработки

В autonomy-20261221 и media-20261221 сначала исполняются локальные испытания. DeepSeek предлагает гипотезу, затем критикует её на второй выборке. Для Astra нужны две проверенные записи и нерешённое противоречие. При обращении за старшим мнением DeepSeek отдельно выбирает способ проверить совет. Только численные результаты независимых испытаний допускают изменение порядка готовых шагов и изолированный черновик. Применение на видео и включение кода из PR в сервер требуют отдельной проверки.

У каждой темы есть запись в SQLite, включающая измерения, риски и продолжение. Внешним моделям доступны только обезличенные описания методов и результаты экспериментов. Изменение исходных условий требует нового испытания. Повтор при потере ответа платного API не автоматический. Общие лимиты сохранены. Личный чат и его бюджет отделены. Остановка разработки сохраняет очередь.

## Goal
Keep recurring cost close to zero without pretending the ChatGPT Free web session is a callable server API. Use deterministic Python wherever a language model adds no value. Use free/open-weight inference only when a reliable provider or local runtime is available and the task is suitable. Escalate to paid OpenAI models only when the expected quality benefit justifies the cost.

## Task tiers
1. **No LLM / deterministic Python**: arithmetic, counters, parsing, schema validation, deduplication, sorting, scheduling, retries, rate limiting, templating, database reads/writes, status commands, permissions, routine workflow transitions. These should never consume tokens.
2. **Free inference tier (optional adapter)**: low-risk classification, tagging, short summaries and first-line customer FAQ where provider quotas, data terms, latency and availability are acceptable. A free provider is not guaranteed uptime; queue and fallback behavior are mandatory. Never send secrets or sensitive customer data to an unapproved provider.
3. **Low-cost paid fallback**: GPT-6 Luna (API model ID `gpt-6-luna`) currently lists Standard short-context text rates of $0.10/1M input and $0.50/1M output tokens. Use only if a free route is unavailable or quality is insufficient.
4. **Medium tasks**: GPT-6.1 Terra ($1/$5 per 1M input/output) or GPT-6.2 Sol ($2/$10), selected by benchmark.
5. **Hard tasks**: GPT-6.3 Astra ($8/$40) for architecture, difficult debugging, critical code review and high-stakes reasoning. Escalation should be selective and logged.

## Current official OpenAI Standard short-context text prices
| Model | Input / 1M | Output / 1M |
|---|---:|---:|
| GPT-6 Luna | $0.10 | $0.50 |
| GPT-6.1 Terra | $1.00 | $5.00 |
| GPT-6.2 Sol | $2.00 | $10.00 |
| GPT-6.3 Astra | $8.00 | $40.00 |

Prices can change and context length/processing tier/caching can change rates. Verify the live pricing page before enabling a model. GPT-6.3 Astra is not cheaper than GPT-6.2 Sol at standard rates; it is 4x higher per input and output token. GPT-6 Luna is the low-cost OpenAI option in the current table.

## Billing facts
ChatGPT Free usage does not provide a callable free API endpoint or API credits. ChatGPT and API billing are separate. A local open-weight model has no per-token provider fee but still consumes CPU/RAM/storage and hosting electricity/compute; Railway's small Free tier is not a suitable place to assume a capable local model can run.

## Implementation requirements
- Separate deterministic task router from provider adapters.
- Provider adapters must expose health, timeout, token usage, rate-limit and error status.
- Retry with bounded exponential backoff; circuit-break unavailable free providers.
- Never loop endlessly or silently fall back to paid models.
- Every paid call must pass explicit per-call, daily and monthly budget guards.
- Monthly owner cap: $15 total across Railway and API (owner-approved 17.12.2026). Keep Railway and API sub-budgets separate; alert before reaching either cap. Default model spending remains disabled until exact sub-budget and current token prices are configured.
- Client-facing workflows: templates/FAQ retrieval/rules first; free model only for suitable low-risk turns; paid fallback only when allowed. Add queueing and handoff when no safe provider is available.
- Benchmark candidate free models against a fixed Russian-language test set before selecting one. Do not select based on brand or assumed quality.

## References
- https://developers.openai.com/api/docs/pricing
- https://developers.openai.com/api/docs/models
- https://help.openai.com/en/articles/9039756-managing-billing-for-chatgpt-and-the-api-platform
