# SKYNET 0.4.0 runtime foundation

This is a technical foundation, not a deployed agent or revenue-generating system. It includes a SQLite queue, event/usage ledger, daily UTC scheduler, configurable OpenAI-compatible Chat Completions client, atomic local spend reservations, Telegram owner allowlist and pause/resume/status/task commands.

## Configure

Set secrets only in Railway Variables or a local untracked `.env`: `OPENAI_API_KEY`, `OPENAI_MODEL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_USER_IDS`. ChatGPT subscriptions do not include API credits. Model availability must be checked against the API account. API budget defaults to zero; configure a positive daily budget and current per-token rates only after owner approval.

For Railway, mount a persistent volume at `/data` and set `SKYNET_DB_PATH=/data/skynet.sqlite3` (this is now the default). Attach a Railway volume at `/data`; without that volume, SQLite state can still be lost when the container is recreated.

Telegram commands: `/status`, `/pause`, `/resume`, `/run <task>`, and `/fetch <https-url>`. The bot accepts only numeric IDs in `TELEGRAM_ALLOWED_USER_IDS`. The owner must start a private chat with the bot before it can message that chat.

## Safe fetch tool

The runtime exposes an explicit `fetch_url` job through Telegram `/fetch`. Set `SKYNET_FETCH_ALLOWED_HOSTS` to a comma-separated exact hostname allowlist, for example `docs.python.org,api.github.com`. Empty allowlist disables fetch. Requests are HTTPS-only, standard port only, have no embedded URL credentials, resolve only public IP addresses, connect to the validated IP while retaining TLS hostname verification, validate every redirect hop, and cap timeout and response size. Do not add arbitrary hosts; allowlist only sources needed for a defined research task.

This is an explicit owner-triggered fetch interface, not yet an LLM tool-calling integration. The model cannot independently invoke it yet. Do not confuse this with unrestricted web browsing.

## Run and test

`python -m skynet_runtime.main`

`python -B -m unittest discover -s tests -v`

## Safety boundaries

No arbitrary shell execution or model-authored Python execution. No customer outreach, publishing, purchases, payments or trading. External fetch is disabled unless an explicit hostname allowlist is configured. Cost tracking is locally estimated and is not authoritative provider billing. There is no automated offsite backup/restore yet.
