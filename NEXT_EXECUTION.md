# NEXT EXECUTION — security hardening and autonomous continuity

## Completed and verified
- Historical archive 0.3.0 ZIP integrity, SHA-256, 47/47 manifest hashes, 25/25 isolated tests.
- Preserved original archive and extracted copy; reconciled archive runtime against current minimal runtime.
- Atomic stale-job recovery, atomic claim, active lease renewal and 30-minute worker heartbeat; two-hour crash-recovery lease.
- Default SQLite path `/data/skynet.sqlite3`; Railway volume still required.
- Guarded model client integrated into runtime; reserves budget before network I/O, settles successful usage, releases on failure.
- Cross-chat continuity docs: `CONTEXT_PROTOCOL.md`, `DECISIONS.md`, dated `CHAT_LOG`.
- Added DNS-pinned HTTPS fetch helper with per-hop redirect validation, TLS hostname verification, allowlist, timeout and response caps.
- Added safe-fetch regression tests; CI run 65 SUCCESS and run 66 SUCCESS:
  - https://github.com/bramanproject/Skynet/actions/runs/50162553975
  - https://github.com/bramanproject/Skynet/actions/runs/50162579983
- Wrote archive security audit: `reconciliation/ARCHIVE_TOOL_SECURITY_AUDIT_2026-12-18.md`.

## Next engineering task — do not skip
1. Port safe fetch into a reviewed tool interface, without modifying the preserved historical archive copy. Keep archived ToolRunner disabled until all findings are fixed.
2. Disable archived `run_tests`: it runs unittest discovery in the same writable workspace as model-authored Python. Do not permit this until an isolated sandbox is implemented and tested.
3. Add bounded Content-Length/body reads to archived control API and model/search response clients.
4. Harden filesystem writes against symlink/TOCTOU races (directory-FD/no-follow approach or isolated workspace).
5. Add Telegram owner identity enforcement, idempotency, and backup/restore tests.
6. Configure provider-side spending limits/alerts before paid API use.
7. Complete full security review, release manifest and backup; only then prepare a merge to main. No deployment yet.

## Cross-chat continuity protocol
At session start, read `CONTEXT_PROTOCOL.md`, `STATUS.md`, `HANDOFF.md`, `DECISIONS.md`, this file, and newest `CHAT_LOG/` entry. At session end, commit updated status/handoff/next execution and a dated log. Continuous automatic capture is a future runtime feature, not currently active.

## Deployment gates
- Railway project exists but no service, persistent volume, or deployment.
- Owner-approved combined ceiling: up to USD 15/month total for Railway + API; no separate $5/$10 sublimits approved.
- Configure provider-side limits/alerts before paid use.
- Never ask owner to send secrets in chat; use Railway Variables.
- No live API calls, Telegram notifications, sales, or revenue are confirmed.
