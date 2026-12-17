# NEXT EXECUTION — security hardening and autonomous continuity

## Completed and verified
- Historical archive 0.3.0 ZIP integrity, SHA-256, 47/47 manifest hashes, 25/25 isolated tests.
- Preserved original archive and extracted copy; reconciled archive runtime against current minimal runtime.
- Atomic stale-job recovery and claim.
- Active task lease renewal: SQLite renewal method plus worker heartbeat every 30 minutes; two-hour lease remains the crash-recovery threshold.
- Regression tests verify active jobs are not reclaimed and completed jobs cannot renew leases.
- Default SQLite path set to `/data/skynet.sqlite3`; Railway volume still required.
- Model response size cap.
- Atomic SQLite spend reservations integrated into actual runtime model client; denial prevents network call; success settles usage; failures release reservation.
- Cross-chat continuity docs: `CONTEXT_PROTOCOL.md`, `DECISIONS.md`, dated `CHAT_LOG`.
- CI run 49 SUCCESS (model spend guard): https://github.com/bramanproject/Skynet/actions/runs/50162007666
- CI run 57 SUCCESS (lease store): https://github.com/bramanproject/Skynet/actions/runs/50162242057
- CI run 58 SUCCESS (worker heartbeat): https://github.com/bramanproject/Skynet/actions/runs/50162261664
- CI run 59 SUCCESS (lease tests): https://github.com/bramanproject/Skynet/actions/runs/50162281247

## Next engineering task — do not skip
1. Inspect the archived autonomy candidate's outbound fetch implementation and design redirect-safe SSRF defenses before integrating any of it. Enforce HTTPS where possible, strict hostname allowlist, resolve/reject non-public IPs, validate every redirect hop or disable redirects, cap Content-Length and streamed bytes, enforce timeouts.
2. Audit archive tools for arbitrary model-authored Python execution, path traversal, and symlink escape. Do not execute agent-authored tests in the trusted test runner.
3. Add tests for Telegram owner identity enforcement, HTTP request body limits, idempotency/recovery, and backup restore.
4. Review model pricing assumptions and configure provider-side spend limits/alerts before any paid model use.
5. Run complete test suites, update release manifest and backup, then security review and merge plan. Do not merge to main yet.

## Cross-chat continuity protocol
At session start, read `CONTEXT_PROTOCOL.md`, `STATUS.md`, `HANDOFF.md`, `DECISIONS.md`, this file, and newest `CHAT_LOG/` entry. At session end, commit updated status/handoff/next execution and a dated log. Continuous automatic capture is a future runtime feature, not currently active.

## Deployment gates
- Railway project exists but no service, persistent volume, or deployment.
- Owner-approved combined ceiling: up to USD 15/month total for Railway + API; no separate $5/$10 sublimits approved.
- Configure provider-side limits/alerts before paid use.
- Never ask owner to send secrets in chat; use Railway Variables.
- No live API calls, Telegram notifications, sales, or revenue are confirmed.
