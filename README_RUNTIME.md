# SKYNET 0.4.0 runtime foundation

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

Schema version 1 uses PRAGMA user_version; existing unversioned databases are copied before the transactional migration. Startup checks SQLite integrity and foreign keys, and refuses a newer schema. The runtime creates one verified local backup per UTC day, up to three daily copies and the newest pre-migration snapshot, in the database directory's `backups/` folder. Snapshots use SQLite online backup (including committed WAL data), atomic non-overwriting publication and mode 0600. A snapshot is limited to 32 MiB with 32 MiB free-space headroom. Backups on the same Railway volume do not protect against loss of that volume. Offsite encrypted backup is not implemented. Recovery is offline: stop runtime, restore into a new filename using `skynet_runtime.backup.restore_to_new_file`, verify, then explicitly switch database path. Never replace an active database or automatically replay restored external operations. Official test runner remains `python -B -m unittest discover -s tests -v`.
