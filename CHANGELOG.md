# CHANGELOG

## 0.3.0 — 2026-12-17 (current main runtime foundation)
- Added SQLite jobs/events/usage store, daily UTC scheduler, configurable OpenAI-compatible client, daily budget/call guards and Telegram numeric allowlist.
- Added Dockerfile, Railway config, environment template, runtime tests and operator docs.
- This is a separate build from the previously created archive also labelled 0.3.0.
- Current main CI: 5/5 tests passed after fixing unittest discovery to use `tests/`.
- Not deployed, not API-connected, not Telegram-connected, not revenue-generating.

## Reconciliation — 2026-12-17
- Located and preserved the owner's original `SKYNET-0.3.0-autonomy-candidate.zip` in the private repository.
- ZIP integrity verified; SHA-256 recorded; 47/47 RELEASE manifest file hashes matched.
- Extracted a read-only source copy; original ZIP left untouched.
- Isolated archived release test suite: 25/25 passed.
- Compared archived autonomy runtime with current main and documented security blockers in `reconciliation/RECONCILIATION-2026-12-17.md`.
- No merge or deployment performed; both 0.3.0 builds remain preserved separately.

## 18.12.2026 — security-hardening-current
- Added stale-job recovery, atomic claim, lease renewal and 30-minute active-job heartbeat.
- Set DB default to `/data/skynet.sqlite3`; Docker prepares `/data`; Railway volume remains a deployment requirement.
- Added atomic SQLite model-call/spend reservations and integrated them into the actual runtime model client.
- Added DNS-pinned HTTPS fetch helper with manual redirect checks, per-hop DNS validation, TLS hostname verification and response caps.
- Added safe-fetch regression suite; CI runs 65 and 66 passed.
- Audited archived autonomy tools and recorded critical arbitrary-code-execution and SSRF findings.
- Added `CONTEXT_PROTOCOL.md`, `DECISIONS.md`, and dated chat log to reduce cross-chat context loss.
- No merge, Railway deployment, API credentials, Telegram credentials, or revenue.
