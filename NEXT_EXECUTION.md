# NEXT EXECUTION — security hardening and autonomous continuity

## Completed and verified
- Historical archive 0.3.0 ZIP integrity, SHA-256, 47/47 manifest hashes, 25/25 isolated tests.
- Preserved original archive and extracted copy; reconciled archive runtime against current minimal runtime.
- Current branch stale-job recovery and atomic claiming implemented.
- Default SQLite path set to `/data/skynet.sqlite3`; Railway volume still required.
- Model response size cap and regression coverage.
- Atomic SQLite spend reservation methods.
- Guarded model client integrated into the actual runtime entry point; reservation happens before network request; denial prevents network I/O; success settles usage; failures release reservation.
- CI run 49 SUCCESS for guarded model integration and transport error handling: https://github.com/bramanproject/Skynet/actions/runs/50162007666
- Added durable cross-chat continuity documents: `CONTEXT_PROTOCOL.md`, `DECISIONS.md`, and `CHAT_LOG/2026-12-18.md`.

## Next engineering task — do not skip
1. Implement task lease heartbeat/renewal in `Store` and worker loop. A legitimately long task must not be reclaimed while still active. Add tests for renewal, expired lease recovery, and safe concurrent claim. Keep the single-worker assumption explicit until multi-worker behavior is tested.
2. Harden external fetch in the archived autonomy candidate before considering any merge: HTTPS-only where possible, strict hostname allowlist, resolve and reject non-public IPs, disable automatic redirects or validate every redirect hop, cap Content-Length and streamed response bytes, enforce timeout.
3. Audit archive tools for arbitrary model-authored Python execution, path traversal, and symlink escape. Do not execute agent-authored tests in the trusted test runner.
4. Add tests for Telegram owner identity enforcement, HTTP request body limits, idempotency/recovery, and backup restore.
5. Review model pricing assumptions and configure provider-side spend limits/alerts before any paid model use.
6. Run complete test suites, update release manifest and backup, then security review and merge plan. Do not merge to main yet.

## Cross-chat continuity protocol
At session start, read `CONTEXT_PROTOCOL.md`, `STATUS.md`, `HANDOFF.md`, `DECISIONS.md`, this file, and the newest `CHAT_LOG/` entry. At session end, commit updated status/handoff/next execution and a dated log. Continuous automatic capture is a future runtime feature, not currently active.

## Deployment gates
- Railway project exists but no service, persistent volume, or deployment.
- Owner-approved combined ceiling: up to USD 15/month total for Railway + API; no separate $5/$10 sublimits approved.
- Configure provider-side limits/alerts before paid use.
- Never ask owner to send secrets in chat; use Railway Variables.
- No live API calls, Telegram notifications, sales, or revenue are confirmed.
