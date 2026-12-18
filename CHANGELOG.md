# CHANGELOG

## 0.3.0 — 2026-12-17 (current main runtime foundation)
- Added SQLite jobs/events/usage store, daily UTC scheduler, configurable OpenAI-compatible client, daily budget/call guards and Telegram numeric allowlist.
- Added Dockerfile, Railway config, environment template, runtime tests and operator docs.
- This is a separate build from the previously created archive also labelled 0.3.0.
- Current main CI: 5/5 tests passed after fixing unittest discovery to use `tests/`.
- Not deployed, not API-connected, not Telegram-connected, not revenue-generating.

## Reconciliation — 2026-12-17
- Preserved original `SKYNET-0.3.0-autonomy-candidate.zip`; ZIP integrity and 47/47 manifest hashes verified; isolated archived suite 25/25 passed.
- Compared archived autonomy runtime with current main; no merge or deployment.

## 18.12.2026 — security-hardening-current
- Added stale-job recovery, atomic claim, lease renewal and 30-minute active-job heartbeat.
- Set DB default to `/data/skynet.sqlite3`; Railway volume remains required.
- Added atomic SQLite model-call/spend reservations and integrated them into the actual runtime model client.
- Added DNS-pinned HTTPS fetch helper with manual redirect checks, per-hop DNS validation, TLS hostname verification and response caps.
- Exposed safe fetch through an owner-triggered `fetch_url` job and Telegram `/fetch`; exact hostname allowlist is empty by default.
- Added runtime tests for allowlist behavior and fail-closed configuration. CI runs 73–80 passed; latest run 80.
- Audited archived autonomy tools and documented critical arbitrary-code-execution, SSRF, request-size, response-size and filesystem race findings.
- Added `CONTEXT_PROTOCOL.md`, `DECISIONS.md`, and dated chat log.
- No merge, Railway deployment, API credentials, Telegram credentials, or revenue.
