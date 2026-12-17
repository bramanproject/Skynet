# CHANGELOG

## 0.3.0 — 2026-12-17
- Добавлен серверный runtime foundation: SQLite queue, event/usage ledger, daily scheduler, configurable OpenAI-compatible API client, budget/call guards, Telegram owner allowlist and commands.
- Added Dockerfile, Railway config, environment template, runtime tests and operator docs.
- API budget defaults to zero; no secrets are committed.
- Local tests: 16/16 passed (11 legacy + 5 runtime).
- Not deployed, not API-connected, not Telegram-connected, not revenue-generating.
