# CHANGELOG

## 0.3.0 — 2026-12-17 (current main runtime foundation)
- Added SQLite jobs/events/usage store, daily UTC scheduler, configurable OpenAI-compatible client, daily budget/call guards and Telegram numeric allowlist.
- Added Dockerfile, Railway config, environment template, runtime tests and operator docs.
- This is a separate build from the previously created archive also labelled 0.3.0.
- Current main CI: 5/5 tests passed after fixing unittest discovery to use `tests/`.
- Not deployed, not API-connected, not Telegram-connected, not revenue-generating.

## Reconciliation — 2026-12-17
- Located and preserved the owner's original `SKYNET-0.3.0-autonomy-candidate.zip` in `reconciliation/incoming/`.
- ZIP integrity verified; SHA-256 recorded; 47/47 RELEASE manifest file hashes matched.
- Extracted a read-only source copy to `reconciliation/previous-0.3.0/`; original ZIP left untouched.
- Isolated archived release test suite: 25/25 passed.
- Compared archived autonomy runtime with current main and documented differences/security blockers in `reconciliation/RECONCILIATION-2026-12-17.md`.
- No merge or deployment performed yet; both 0.3.0 builds remain preserved separately.

## Reconciliation hardening preparation — 2026-12-17
- Created working branch `reconcile/0.4.0-security-hardening-current` from current main.
- Updated HANDOFF, NEXT_EXECUTION and session log with verified archive facts, approved budget ceiling and security blockers.
- Removed one-off diagnostic workflows; retained reproducible archive verification and current CI.
- Latest current-main CI after documentation updates: SUCCESS.
