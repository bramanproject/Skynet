# NEXT EXECUTION — 0.3.0

1. Confirm explicit monthly spending ceiling for Railway and model API; no amount has been approved.
2. Create Railway project/service only after budget approval; connect private GitHub repository.
3. Attach persistent volume mounted at /data; set SKYNET_DB_PATH=/data/skynet.sqlite3.
4. Configure secrets only in Railway Variables: OPENAI_API_KEY, OPENAI_MODEL, TELEGRAM_BOT_TOKEN, TELEGRAM_ALLOWED_USER_IDS. Agree on current token prices and positive daily budget before enabling model calls.
5. Deploy and verify SUCCESS, persistence after restart, Telegram owner allowlist, pause/resume, daily scheduling and budget guards.
6. Add offsite backup/restore, web research integration, health checks and alerting before widening autonomy.
