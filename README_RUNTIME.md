# SKYNET 0.4.0 runtime foundation

## 2026-12-19 · Уникальные проекты и вакансии за 24 часа

/screening показывает уникальные карточки с корректной ссылкой и совпадения хотя бы в одной успешной проверке за последние 24 часа. /plan показывает общий итог. Интервал открыт слева и закрыт справа. Это время наблюдения, а не публикации или оплаты. Повторы считаются по идентификатору площадки. Для двух лент Dev Remotely используется общий идентификатор, при пересечении совпадений приоритет у контрактных вакансий. По разным площадкам одинаковое описание не объединяется. Сумма по лентам может превышать общий итог. Для актуальных предложений с учётом срока и предпочтений используется /work. В историю записываются только время и отпечатки идентификаторов, до 48 успешных выборок на ленту. Просроченные данные исключаются при чтении, удаляются при следующей успешной записи. Отключённые ленты не учитываются. До первой успешной выборки данных нет.

## 2026-12-19 · Расширение источников и автономная разработка

SKYNET_WWR_FEED=1 подключает [публичную RSS We Work Remotely](https://weworkremotely.com/remote-job-rss-feed) категории программирования. По умолчанию выключено. Проверка не чаще раза в час. Прямые ссылки с указанием источника. Нужны дата в пределах 48 часов, мировой регион, признак контракта и совпадение темы. Неопределённые условия не принимать. Записи r… относятся к вакансиям. При блокировке источник останавливается. /screening показывает счётчики, /work — отбор, /sales — частные черновики.

## 2026-12-19 · Постоянная коммерческая цель

После подтверждения резервной копии и при активном пульте каждые 60 секунд проверяются уже загруженные ленты. Расписание сетевого сбора не меняется. На каждый день UTC проверяются четыре учебных примера. Предложение включает только подготовку на вымышленных данных, первый этап и черновик. Сначала разовые проекты, затем контрактные вакансии. Не более трёх на владельца. Требуются присутствие в последней успешной выборке, действующий срок, отсутствие отрицательной оценки и проверенный пример. Снимок источника годен до часа, для Himalayas до двух часов. Старая карточка повторно проверяется при чтении.

В пульте доступны /sales, «Что с продажами?», /sales номер и /sales demo. Прежняя /work показывает более широкую подборку. /pause останавливает новую подготовку. Три успешных проверки подряд без совпадений отмечаются в /screening. Две независимые площадки с таким результатом дают основание для предложения в /learn. Черновики остаются в пульте. Новых сетевых запросов, отправки откликов и платежей нет.

## 2026-12-19 · Восстановление и отбор заказов

В GitHub две сессии Chrome используют один временный учебный профиль. Первая прерывается после нажатия кнопки сохранения до сверки. Вторая открывает ту же локальную страницу и заново читает результат. Проверяются суммарное число нажатий и точное совпадение отчётов. Журнал SQLite хранит идентификаторы учебной очереди, отпечатки и состояния. Если запись ожидалась, но её нет, автоматического повтора не будет. Одно подтверждение не переносится между разными партиями. Рабочие данные и внешние сайты не используются. Шестая ежедневная проверка на сервере моделирует тот же разрыв без браузера, с временной базой.

Команда /screening или «Почему нет заказов?» показывает последний ответ каждой ленты. Для новых проверок Dev Remotely и Himalayas даётся одна причина на запись, повторные ссылки учитываются всей группой. Причины хранятся как счётчики. Для старых выборок и RSS есть только общая статистика. Числа могут отличаться от /work из-за срока жизни, дедупликации и оценок владельца.

## 2026-12-19 · Сверка очереди счетов

В личном Telegram доступны /invoice demo, /invoice help и сверка одним сообщением до 50 строк без заголовка, до 4000 символов в теле команды.

```text
/invoice 350
код;ед;количество;цена;сумма
A1;шт;3;120;350
```

Итог совпадает с указанной суммой, но произведение неверно. Принимается и заголовок sku;unit;qty;price;amount. Одна валюта, цены с налогами, количество до трёх десятичных знаков, цены и суммы до двух. Для строк применяется округление половины вверх. Одинаковые строки отмечаются без удаления. Реальный прайс не подключён. Команда проходит через Telegram и обрабатывается в памяти сервера, без записи таблицы в базу и обращения к модели. Использовать вымышленные коды без личных данных и реквизитов. Пересланные сообщения не являются командами.

Учебный сценарий в Chrome загружает четыре файла, сверяет три, пропускает повреждённый и повторяет цикл в той же вкладке. Для каждой записи сверяются отпечаток входа и результат. Внешние адреса, банковские операции, публикация и управление учётными записями не поддерживаются. Ежедневный тест в Railway проверяет тот же обработчик на трёх вымышленных таблицах в памяти.

## 2026-12-19 · Проверка способов отбора

/lab или «Как ты учишься?» показывает результат ежедневного опыта и оценки владельца. Пример /work 123 + или /work 123 -, сброс /work 123 0. Номер брать из /work. Данные оценок остаются локально. Автоматических отправок нет. [Методика](research/AUTONOMY_2026-12-19.md)

## 2026-12-19 · Самостоятельность и проверка навыков

/learn или «Чему ты научился?» показывает учебные проверки и текущие пробелы. /access или «Что мешает?» показывает препятствия. Обе команды доступны владельцу в личном пульте, работают без модели. /pause останавливает новые проверки. [Этапы и границы](research/AUTONOMY_2026-12-19.md)

A limited server pilot exists; this code is the runtime foundation, not a verified revenue-generating system. It includes a SQLite queue, event/usage ledger, daily UTC scheduler, configurable OpenAI-compatible Chat Completions client, atomic local spend reservations, Telegram owner allowlist and pause/resume/status/task commands.

## Configure

Set secrets only in Railway Variables or a local untracked `.env`: `OPENAI_API_KEY`, `OPENAI_MODEL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_USER_IDS`. ChatGPT subscriptions do not include API credits. Model availability must be checked against the API account. API budget defaults to zero; configure positive daily and monthly budgets and current per-token rates only after owner approval.

For Railway, mount a persistent volume at `/data` and set `SKYNET_DB_PATH=/data/skynet.sqlite3` (this is now the default). Attach a Railway volume at `/data`; without that volume, SQLite state can still be lost when the container is recreated.

Telegram commands: `/status`, `/pause`, `/resume`, `/run <task>`, and `/fetch <https-url>`. The bot accepts only numeric IDs in `TELEGRAM_ALLOWED_USER_IDS`. The owner must start a private chat with the bot before it can message that chat.

## Safe fetch tool

The runtime exposes `fetch_url` through Telegram `/fetch` and the restricted LLM tool-calling loop. Set `SKYNET_FETCH_ALLOWED_HOSTS` to a comma-separated exact hostname allowlist, for example `docs.python.org,api.github.com`. Empty allowlist disables fetch and hides the tool schema. Requests are HTTPS-only, standard port only, have no embedded URL credentials, resolve only public IP addresses, connect to the validated IP while retaining TLS hostname verification, validate every redirect hop, and cap timeout and response size. Do not add arbitrary hosts; allowlist only sources needed for a defined research task.

The model may call only this read-only tool: at most two fetches per job, three model rounds, URL length <= 2,048 characters, tool result <= 12,000 characters. Each model round uses the guarded model client and SQLite spend reservation. Tool calls are audited. This is not unrestricted web browsing or bulk ingestion.

## Run and test

`python -m skynet_runtime.main`

`python -B -m unittest discover -s tests -v`

## Safety boundaries

No arbitrary shell execution or model-authored Python execution. No customer outreach, publishing, purchases, payments or trading. External fetch is disabled unless an explicit hostname allowlist is configured. Cost tracking is locally estimated and is not authoritative provider billing. There is no automated offsite backup/restore yet.


## Capability evolution and external services

See [`CAPABILITY_EVOLUTION_AND_SERVICE_OPS.md`](CAPABILITY_EVOLUTION_AND_SERVICE_OPS.md) for the planned controlled self-improvement lifecycle, durable capability registry, knowledge retention/expiry rules, account and service operations, phone verification boundaries, and action-specific payment approvals. This is an architecture policy, not yet implemented in runtime.


## Owner control center roadmap

Telegram is intended to become the first owner control plane, with a future private Skynet web/mobile app reusing the same backend command, job, approval and audit services. The detailed design is in CONTROL_CENTER_AND_HUMAN_VERIFICATION.md.

The current Telegram adapter is text-only and supports /status, /pause, /resume, /run and /fetch. Voice transcription, forum-topic routing, CAPTCHA/human-verification handoff, service/subscription inventory, approval ledger, payment-method changes and the web dashboard are not implemented. Do not assume a listed future feature is available.


## Human-verification handoff foundation

The SQLite store now has a persistent human-handoff record foundation. It stores only a sanitized HTTPS origin, not URL paths, query strings or session tokens. An owner's report that they completed a challenge is not treated as provider verification; a trusted provider adapter must confirm it. The detector, browser/provider adapter, Telegram notifications and task-resume integration are not yet implemented, and CI for the latest handoff changes is pending.


## Local database recovery

Schema versions 1–3 use PRAGMA user_version; existing unversioned databases are copied before the transactional migration. Startup checks SQLite integrity and foreign keys, and refuses a newer schema. The runtime creates one verified local backup per UTC day, up to three daily copies and the newest pre-migration snapshot, in the database directory's `backups/` folder. Snapshots use SQLite online backup (including committed WAL data), atomic non-overwriting publication and mode 0600. A snapshot is limited to 32 MiB with 32 MiB free-space headroom. Backups on the same Railway volume do not protect against loss of that volume. Offsite encrypted backup is not implemented. Recovery is offline: stop runtime, restore into a new filename using `skynet_runtime.backup.restore_to_new_file`, verify, then explicitly switch database path. Never replace an active database or automatically replay restored external operations. Official test runner remains `python -B -m unittest discover -s tests -v`.

## Free source collection

Set SKYNET_EVIDENCE_SOURCES to up to five explicitly approved public HTTPS URLs, one per line, with exact hosts in SKYNET_FETCH_ALLOWED_HOSTS. Daily acquisition runs without model credentials and stores bounded text, hashes, source URL and timestamps. No URLs are discovered or automatically approved. Do not place secrets, signed URLs or sensitive data in configured sources. The exact host quota is two attempts per UTC day. A deterministic rotation selects from larger groups without skipping later URLs forever. A stale scheduled task cannot consume the next day's quota. Only complete, uncompressed HTTP 200 responses qualify. Scheduled redirects stay on the same host and must pass checks before the next request.

## Optional cached assessment

Keep `SKYNET_CACHED_DIGEST=0` and API budgets at zero for the no-model pilot. The owner can check aggregate daily collection counts in a private Telegram chat with `/sources` once connected. The command performs no model or source request.

After separate spending approval, provider-side limits and alerts, and verified pricing, `SKYNET_CACHED_DIGEST=1` replaces both scheduled live research and scheduled commercial URL reviews. The runtime waits for the current collection batch to finish, then submits at most one scheduled assessment per UTC day via the guarded client. Manual owner requests are separate and share the API budget. Empty, stale, duplicate, revoked, or failed evidence does not qualify. Model input contains up to five excerpts of 2,000 characters apiece. The assessment has no tools. It is a hypothesis for review, never an order or a confirmed payment.

Schema v3 records source provenance and normalized text hashes transactionally before dispatch. A rejection by the local budget guard frees those hashes for a future day. Ambiguous failures keep them blocked for manual reconciliation. The ledger is local to this DB and stores hashes and references, not historical page bodies. Recovery from an older snapshot requires reconciliation before enabling model calls. The single-volume backup still needs an independent offsite copy.


## Stage A integration and Stage B recovery / acquisition — 2026-12-18
- All Stage A final docs/code CI at 76c194b passed (103 tests plus Docker). Fast-forwarded the engineering branch from 784547b to 76c194b, no main or Railway change. PR #2 was still open when immediately queried; branch contains its commits. Repository remains private; server was Online with one replica and no active issues at start of cycle.
- Database schema versions via PRAGMA user_version: v1 transactionally adopts legacy tables and additive columns; v2 adds research source registry and daily fetch reservations. Startup integrity and FK checks, refusal of newer versions, pre-migration verified SQLite online backup. Daily local copies include committed WAL; max 32 MiB per copy, free-space headroom 32 MiB, three daily + latest pre-migration retained, atomic no-overwrite publication, mode 0600. Restore to a new file only, no automatic replacement. CI run 50279857538 verified 109 tests, including six new recovery tests and Docker smoke. Actual live Railway restore and offsite encrypted backups remain unverified/unimplemented. Same-volume snapshots cannot protect against loss of the volume.
- Added independent no-model source acquisition, opt-in SKYNET_EVIDENCE_SOURCES (max five configured URLs, exact existing HTTPS host allowlist; no query/fragment/credentials); durable registry (max 30 historical sources), up to five source attempts/day, two per exact host/day, one per URL/day, daily idempotency. Same-host validated redirects, 200 KB response ceiling, supported textual content types, bounded HTML text extraction, normalized text max 12k, raw/text SHA256 and provenance, latest cached evidence and change timestamp. No discovery of unapproved URLs, paid model calls, outreach or sales. No conditional HTTP cache, no synthesis from cache yet. Research sources remain unset in current server; no real ingestion verified. Code/tests at 34401f1; combined CI 50280424159 was pending when checked. Seven additional source tests. New settings and limits are conservative engineering defaults, not permanent approved capacities.
- Official runner remains python -B -m unittest discover -s tests -v, documented in README_RUNTIME.md. Next: verify latest combined CI, review source quota/cache edge cases, add synthesis using cached evidence only when funded; prepare separate approved deployment and Telegram setup. Provider hard/actual spend gate remains open. No changes to live deployment, no API secrets, no external paid actions. No ZIP update.

## Private FL.ru inbox (schema v4, engineering branch)

Use /lead followed by one full www.fl.ru HTTPS project URL, or forward a text or caption with a direct project URL to the bot from an allowlisted private account. Telegram text_link entities are supported. A forward marked by Telegram is never treated as a command or sent to the model. For copied text use /lead explicitly. The bot does not resolve redirects, collect the page, verify availability, or automatically receive another bot's notifications.

Use /inbox to inspect the last five notices. The local table holds at most 100 per owner, deduplicated by project number. A replay does not extend the seven-day window. Expired entries are pruned on the next inbox read or import. Backup snapshots may retain prior state. The stored fields are owner ID, project number, URL, status and first receipt time. /demand remains a separate cached-page check. The two lists are not a financial ledger.

For an approved pilot, set TELEGRAM_BOT_TOKEN and TELEGRAM_ALLOWED_USER_IDS through the service's private Variables UI. Never send secrets to chat. Keep budgets at zero. Test /status, /lead, /inbox, rejection of an unauthorized sender, and /pause followed by /resume in a private conversation. Verify the database backup before rollout and check the actual deployed commit. Do not submit applications automatically.

## Owner onboarding · private Telegram bot

Use a dedicated, unused bot created with [BotFather](https://t.me/BotFather). Do not share bot tokens with other services or use a bot that already has a webhook. Enter TELEGRAM_BOT_TOKEN only in private Railway Variables. Never put it into a chat, log, ticket or screenshot.

With only the token set, the server polls for direct messages and replies to /start and /id with the sender's own numeric ID. It never assigns permissions automatically. Enter the number from your own private conversation into TELEGRAM_ALLOWED_USER_IDS in Railway. After applying the settings, verify /panel and /status. Token-only mode does not start notification delivery. When configured, only allowlisted users in their own private chat can control the service. A public channel needs a separate plan. No publishing module is active.

Without a funded model, use /panel, /status, /sources, /inbox, /tasks, /pause and /resume. Plain model questions are not queued. Pause blocks new worker claims and does not cancel running work or stop Telegram polling.

## Owner shortcuts and synthetic probe

Exact Russian phrases in the private owner chat open existing read-only reports locally. Examples include «что в очереди?», «покажи заказы» (forwarded inbox), «что с сервером?» and «финансы» (RUB ledger). No natural-language state changes.

The optional maintenance command `python -m skynet_runtime.free_probe` is disabled by default and never scheduled. Before activation verify regional/model eligibility, provider retention, zero pricing, a dedicated account/key with no billable balance, no auto-recharge and no routing overrides. The request filters alone cannot guarantee billing. Set SKYNET_PROBE_ENABLED=1, SKYNET_PROBE_MODEL (specific vendor/model:free), SKYNET_PROBE_PROVIDER (single provider slug) and SKYNET_PROBE_KEY privately for the process only. Use one persistent database for the pilot. Each attempted request consumes the UTC day's slot in settings even on failure. It is separate from paid usage counters. Only the fixed arithmetic prompt goes out. No Telegram input, redirects, tools, retries or paid fallback. Success requires exact model, expected answer and numeric zero cost in the response. Verify actual routing and charges independently before any expansion.

## Private response drafts

«Подходящие заказы» opens /demand. Eligible current cached cards are ordered by number of distinct matched topics (CRM, Telegram bots, tables, API). This heuristic measures keyword overlap only. /draft NUMBER checks the same approved cache again, then builds a fixed draft for the first matching topic. No outbound client channel exists here.

For a forwarded FL.ru brief, include a single direct project link, budget label, description, publication date/time and reply marker. A matching brief can yield a one-time preview in the private chat. The stored inbox keeps its original limited fields. /draft does not recover forwarded text. A link alone saves an unverified notice. Confirm actual availability, scope and reply charges on the platform.

## Owner activity summaries

/brief or «сводка» reads the previous 24 hours of local counters. /brief off and /brief on control future scheduled reports per owner. When the service is online and unpaused during 20:00–20:59 Moscow time, it checks every five minutes for activity in the 24 hours ending at 20:00. One job per owner per date at most, with the existing delivery retry policy. Already prepared notifications may still arrive. No backfill outside that window. The report counts newly saved unique notices, completed/failed owner work excluding summaries, and successful/failed shared source collection. No message bodies, model calls or external searches. ChatGPT scheduled searches are separate and never synced automatically to Railway.

## Private task progress

/progress, «прогресс» or «отчёт» shows owner-scoped all-time counts and up to three recent job IDs per status, excluding scheduled summaries. It reads local records only. No message text or external search activity is included. For the wider project see INVESTOR_STATUS.md and the separate daily ChatGPT report.

## Director and optional private reasoning

The director runs locally on startup and once per new UTC day when unpaused, keeping the latest assessment per owner. /plan generates a fresh recommendation; /plan saved reads the scheduled snapshot. This rules-based service reads approved local records only. It does not trigger outreach, access ChatGPT searches or spend money.

Optional DeepSeek Flash chat is a separate server worker. A dedicated DEEPSEEK_API_KEY in private Railway variables, one Telegram owner, funded background inference off and explicit owner authorization are required. Do not enable until the owner accepts terms, data sharing, and spending and provider-side funding controls are verified. /ai shows readiness, /ai off revokes future dispatch. A 30-day window starts once and is not extended by toggling. No paid scheduled work. The private pilot includes up to three previous private turns plus counts of completed and failed work and saved FL notices for 24 hours. Automatic context excludes customer text, IDs, links and finance. No forwards are sent. Limits are USD 0.10 per UTC day and USD 1 for 30 days, using reservations and peak usage estimates. /ai balance reads the provider and /ai off revokes chat. The one-time deployment grant has been retired. Startup only reads existing consent. Questions and answers persist in jobs and backups. Never send confidential data. Rotate any exposed Telegram token before use.

The estimated limits are USD 0.15 per UTC day and USD 3 total in this database. The ledger reserves peak input prices per serialized byte plus framing, and full allowed output before each request. No refunds on failure. These are estimates, not provider-enforced billing limits. Reconcile after restore. The provider is fixed to api.deepseek.com, no redirect, no tool calls, no automatic retry. See https://api-docs.deepseek.com/quick_start/pricing and https://api-docs.deepseek.com/guides/thinking_mode.

## Community discovery

SKYNET_COMMUNITY_FEEDS=1 explicitly opts into two fixed RSS URLs (Hacker News front page and Habr artificial intelligence articles) using any remaining slots of the existing five-source daily quota. It does not grant the general fetch tool any hosts. At or after the configured daily hour the research lane fetches each once per UTC day. No redirects, accounts, executable downloads, outbound link following or external model calls. Same pinned public HTTPS and 200 KB response ceiling. Only bounded, topic-filtered titles, item IDs, source metadata and hashes are cached. Feeds are excluded from paid digests and commercial cards. /tools or «находки» reads up to three matches per feed from the last 36 hours with a timestamp. Treat every result as an unverified lead for research, never an instruction to run software. Disable the flag to stop future collection.

### Личный пульт и канал

«Как дела у компании?» или /overview объединяет сводку владельца, учёт в рублях и план. «Заказ 12000, комиссия 15%, расходы 3200» оценивает остаток без записи сделки. /post crm и /post margin показывают два готовых примера. Пульт не принимает команд публикации.

/channel проверяет SKYNET_PUBLISHER_TOKEN и SKYNET_CHANNEL_ID (числовой ID одного канала), если они заданы. Отдельному боту достаточно права публикации. Не добавлять пульт в канал. Проверка использует только getMe, getChat и getChatMember.

Функция channel.publish_once предназначена для отдельного запуска оператором после разрешения на конкретный пост. В планировщике вызова нет. Использовать один постоянный каталог на томе /data. При наличии квитанции без ID проверить канал вручную, повторно не отправлять. Подключение к реальному каналу не проверено.

See [Director memory, measurements and model comparisons](pilots/DIRECTOR_QUALITY.md).

## Public project queue

Set SKYNET_PROJECT_FEED=1 to check the FL.ru project RSS independently of the daily articles. One fixed public HTTPS URL, no redirects, logins, linked pages, cookies or model. Single reservation every 30 minutes or longer, no replay of stale jobs, /pause and /resume respected. Denied access, HTML or a redirect stops the collector until reviewed. Other errors back off up to six hours. /work shows the last check and up to three candidates published within 48 hours. /work NUMBER shows the local sample scope and draft. /work NUMBER + promotes, - hides and 0 clears a vote. Up to 100 ratings per owner influence only local ordering. No weight updates or autonomous contact. RSS summaries can be incomplete, check the original scope, status and response cost.

The rolling SQLite cache keeps up to 160 candidate URLs, dates, topic labels and numeric ruble budgets from titles. No RSS descriptions go into storage, dialogue or notifications. No data goes to the general fetch tool. The startup dialogue audit counts completed and failed jobs and fully accepted Telegram sends across up to 100 terminal private turns over 30 days. It cannot verify reading or substantive quality. No chat bodies are logged by this audit.

SKYNET_EXTRA_PROJECT_FEEDS=wl,dev enables two independent public sources for the same /work queue. Weblancer project numbers start with w. Dev Remotely jobs start with d and require an explicit remote freelance listing with global or Russian location. Its fixed JSON query follows https://devremotely.com/feeds. Individual sources have independent clocks, size limits, diagnostics and stop states. No application links are followed. A refused source stays stopped across restarts. Pausing affects all sources.

Add contract to SKYNET_EXTRA_PROJECT_FEEDS to include a separate, fixed Dev Remotely contract query with the same age, location and topic filters (prefix c). Contract listings are leads for review and may require individual developers. Source markers w, c, d distinguish IDs. Check /work and the timestamp on each listing before using any draft. Contact, payments, applications and model access stay off.

Run python -B -m pilots.crm_product > Skynet-CSV.html to produce the standalone UTF-8 audit page. It needs no account or server. It accepts anonymised CSV/TSV files or pasted text and exports numbered findings without input values. The isolated Chrome check in tests/test_browser_and_gemini.py covers sample selection, paste, actual upload and download, privacy, errors and 390/1024 px layout. It has no Telegram command input, network access to marketplaces, live customer files or server credentials.


SKYNET_EXTRA_PROJECT_FEEDS also accepts him. Once per hour or less, read the first page of the official Himalayas contractor search for RU (https://himalayas.app/api). Use a separate 768,000-byte ceiling for up to 20 descriptions. Do not follow external links or persist the descriptions. Prefix h. Display the original Himalayas page only, no apply button. Require an unexpired, geographically compatible contractor role updated within 48 hours. An update date is not the original publication date. Do not present a contract vacancy as a client order or assume an agency may apply. Discard missing entries on the next successful snapshot. The public listings never become private AI input.

## Offline invoice preflight

The owner-only /invoice command renders a synthetic example. No real invoice uploads through Telegram. Run python -B -m pilots.invoice_review for a demonstration JSON report. The Python function reconcile accepts at most 500 UTF-8 semicolon-delimited rows with sku, unit, qty, price and amount columns in that order. Pass the declared total and a mapping from (sku, lowercase unit) to inclusive low and high prices as decimal strings. Use one currency, positive quantities with up to three decimal places and unit prices including tax, rounded half up to cents on each line. No discounts, returns, multiple taxes, OCR, payment or auto-correction. The total comparison uses the supplied line amounts independently of the multiplication checks. Missing reference prices are marked for review. Limits in the demo are fictional.

The pilot responds to a [public request for local invoice processing](https://www.fl.ru/projects/5532857/raspoznavanie-schetov-ot-postavschikov-pdf-excel-word-skanyi-foto.html). It covers a validation component only. The listing was found by a separate web search. No bid, files from the customer, previous client references or production accuracy claims.

## Частные проверки по проектам

После резервного копирования и подготовки /sales фоновый цикл находит актуальные проекты CRM и таблиц с признаками проверки почты или сумм. Для вакансий испытания не запускаются. Из текста сохраняются только дополнительные метки сценариев. Ключ задания включает владельца и подпись конкретной версии карточки. Проверка актуальности выполняется до и после планирования. У задания нет адресата для отправки сообщений.

Обычный режим использует локальный план. Исполнитель создаёт вымышленные строки и проверяет каждую метку результата. /plan считает только подтверждённые проверки текущей подборки. /sales показывает статус и номер для /result. Ошибки и пропуски не подтверждают успех. Проверка не оценивает качество решения полной задачи клиента.

Эксперимент с DeepSeek Flash по умолчанию выключен. Для отдельного согласованного периода нужны SKYNET_PROBE_MODEL=1, положительные SKYNET_PROBE_DAILY_USD, SKYNET_PROBE_MONTHLY_USD, SKYNET_PROBE_CALLS_PER_DAY и конечная дата SKYNET_PROBE_UNTIL_UTC в ISO 8601 с часовым поясом. Используется существующий ключ DeepSeek только при одном владельце и выключенном общем фоновом клиенте. Параметры личного чата не изменяются. Средства у провайдера общие, расчётный учёт фоновых вызовов идёт через usage и model_reservations с учётом уже записанных там расходов. Это не жёсткий предел счёта провайдера. Месячное окно календарное UTC. Перед активацией сверить тарифы и согласовать расходы.

На вход идут только коды проверок. Модель не получает текст, ссылку, цену, историю, идентификаторы и инструменты. Неизвестные сценарии, недоступность модели и отказ бюджета приводят к локальному плану без повторного вызова.

## Фоновый пилот директора

SKYNET_DIRECTOR_TRIAL=1 вместе с настроенным планировщиком добавляет один экзамен на 30 вымышленных заявках, ежедневный выбор локальной проверки по счётчикам и генерацию учебных сценариев тестирования импорта. Отключение SKYNET_PROBE_MODEL останавливает все эти модельные вызовы. Пауза приостанавливает запуск новых задач. Для просмотра использовать /trial. На старте сохраняется отдельная проверенная локальная копия SQLite до запуска работников.

Отдельный журнал резервов в settings привязан к первому сроку окончания UTC. Без сброса при перезапуске или смене месяца. Пределы 10, 15 и 25 USD. Резерв по пиковым ценам с запасом за вход и максимальным выходом учитывается целиком даже при ошибке. Это оценка приложения, реальное списание проверяется у поставщика. При изменении значения даты после первой резервации запросы блокируются. Разные календарные дни UTC могут попадать в неполные сутки пилота. Самообновление программ и внешние действия не включены.
