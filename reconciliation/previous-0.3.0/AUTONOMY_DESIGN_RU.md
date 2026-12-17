# Skynet Autonomous Runtime — design draft 0.1

## Purpose
Move recurring work out of ChatGPT chat into a persistent Railway process. ChatGPT remains the architect/reviewer; the deployed runtime owns its queue, scheduler, model API calls, task history and health endpoint.

## Included in this candidate
- Durable SQLite task queue with event log and recurring daily internal audit.
- Worker loop that claims queued tasks and records completion/failure.
- OpenAI-compatible model adapter with configurable primary and escalation providers.
- Bounded tool loop: list/read/write project text files, run the fixed unittest suite, fetch HTTPS pages only from an explicit hostname allowlist.
- Authenticated task API; public health endpoint.
- Optional owner-only Telegram bot: `/start` binds the first owner chat, `/task`, `/status`, `/pause`, `/resume`, `/help`; task completion/failure notifications.
- Docker/Railway deployment descriptors and environment-variable template.

## Deliberate safety limits
- No arbitrary shell execution; only a fixed unittest command is exposed.
- No reading secret files or writing `.env` files.
- No external purchases, customer messaging, publishing, bids, contracts, payments or account changes.
- Model API keys and control token must be stored as Railway Variables, never in Git or chat.
- The current `write_file` tool writes only inside the mounted workspace and has a file-extension allowlist. Production must still add git-branch isolation and patch review before allowing unattended changes to core files.

## Important gaps before production
1. Worker and HTTP API are separate processes; Railway deployment should use two services from this repo, sharing a persistent volume for `/data` and a controlled workspace volume/repository checkout. Do not deploy the current single Docker start command and assume the API is also running.
2. Add budget accounting from provider usage fields and hard monthly/daily spend caps before enabling recurring model calls.
3. Add a dedicated isolated coding sandbox/container for arbitrary test/build commands; do not broaden the current tool runner to unrestricted shell.
4. Telegram is implemented as an optional control/notification channel. Owner must create a bot via BotFather and store `TELEGRAM_BOT_TOKEN` in Railway Variables; the first `/start <pairing-code>` with a matching secret `TELEGRAM_PAIRING_CODE` binds the owner chat. This prevents a random first user from claiming the bot. Do not publish the bot token.
5. Add backups and restore tests for SQLite and workspace.
6. Add external web-search integration for runtime. DeepSeek Search & Fetch API is now wired for live web search and page retrieval. Successful requests are budgeted at the documented $0.75 per 1,000 calls; the model usage and web-tool usage share the monthly cap. The API key can be the same DeepSeek key as the primary model key.
7. Add task leases/recovery for a worker killed mid-task, concurrency controls and idempotency.
8. Add privacy/legal review and country/payment setup before commercial operation.

## Model strategy
Primary low-cost provider and escalation provider are configurable OpenAI-compatible endpoints. A cheap model handles routine extraction/planning; a stronger model is called only when the primary explicitly emits `[[ESCALATE_TO_STRONG_MODEL]]`. This is a first routing mechanism, not a proven quality optimizer. Add evaluation tasks and measured escalation criteria before relying on it.

## Budget controls
`MAX_MONTHLY_SPEND_USD` defaults to `0.00`, so the model worker will not make billable model calls until the owner sets an approved positive limit in Railway Variables. The runtime estimates the next call's worst-case token reservation before sending it, records actual token usage/cost from provider responses in SQLite, and uses a fixed output-token cap. Estimates are conservative and provider prices can change; configure the per-million rates from current provider rate cards. This is a guardrail, not a billing guarantee from the provider.

## Railway deployment shape
Deploy one service from the private Skynet repository. Attach a persistent volume mounted at `/data`. The container supervisor starts both the authenticated control API and the worker in one service, so they share the same SQLite database and workspace. Configure the service's public domain only if remote task submission is needed; keep `CONTROL_API_TOKEN` strong and never expose it in browser code. Add the environment variables from `.env.example` in Railway's Variables UI. The service is intentionally not production-ready until keys, a nonzero budget cap, backups and a private repo are configured.
