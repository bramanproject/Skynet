# SKYNET 0.3.0 runtime MVP

This is a technical foundation, not a deployed agent or revenue-generating system. It includes a SQLite queue, event/usage ledger, daily research scheduler, configurable OpenAI-compatible Chat Completions client, API call and estimated-spend guards, Telegram owner allowlist and pause/resume/status/task commands.

## Configure

Set secrets only in Railway Variables or a local untracked `.env`: `OPENAI_API_KEY`, `OPENAI_MODEL`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_USER_IDS`. ChatGPT subscriptions do not include API credits. Model availability must be checked against the API account. API budget defaults to zero; configure a positive daily budget and current per-token rates only after owner approval.

For Railway, mount a persistent volume at `/data` and set `SKYNET_DB_PATH=/data/skynet.sqlite3` (this is now the default). Attach a Railway volume at `/data`; without that volume, SQLite state can still be lost when the container is recreated.

Telegram commands: `/status`, `/pause`, `/resume`, `/run <task>`. The bot accepts only numeric IDs in `TELEGRAM_ALLOWED_USER_IDS`. The owner must start a private chat with the bot before it can message that chat.

## Run and test

`python -m skynet_runtime.main`

`python -B -m unittest discover -v`

## Safety boundaries

No arbitrary shell execution, customer outreach, publishing, purchases, payments or trading. No web-search tool is connected to this runtime yet. Cost tracking is estimated from manually configured rates and is not authoritative provider billing. There is no automated offsite backup/restore yet.
