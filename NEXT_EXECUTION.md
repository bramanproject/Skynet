# NEXT EXECUTION — security hardening and autonomous continuity

## Completed and verified
- Historical archive 0.3.0 ZIP integrity, SHA-256, 47/47 manifest hashes, 25/25 isolated tests.
- Preserved original archive and extracted copy; reconciled archive runtime against current main.
- Atomic stale-job recovery, atomic claim, active lease renewal and 30-minute worker heartbeat; two-hour crash-recovery lease.
- Default SQLite path `/data/skynet.sqlite3`; Railway volume still required.
- Guarded model client integrated; reserves local spend/call allowance before network I/O, settles successful usage, releases on failure.
- Cross-chat continuity docs: `CONTEXT_PROTOCOL.md`, `DECISIONS.md`, dated `CHAT_LOG`.
- DNS-pinned HTTPS fetch helper with manual per-hop redirect checks, TLS hostname verification and response caps.
- Safe fetch integrated as owner-triggered `fetch_url` job and Telegram `/fetch`; exact hostname allowlist in `SKYNET_FETCH_ALLOWED_HOSTS`, empty by default.
- Safe-fetch runtime tests and CI runs 73–80 SUCCESS; latest: https://github.com/bramanproject/Skynet/actions/runs/50217324657
- Archived autonomy security audit documents arbitrary model-authored Python execution and SSRF/API/filesystem issues.

## Next engineering task — do not skip
1. Add a narrow LLM tool-calling loop that can invoke ONLY the safe fetch tool. Strict JSON schema, exact allowlist, bounded URL, bounded tool iterations, bounded output, audit events, and tests. No shell, Python, file-write or arbitrary fetch tool.
2. Test that disabled allowlist, unlisted host, malformed tool call, and iteration exhaustion fail closed without network access.
3. Keep archived `run_tests` disabled. Design a real isolated code sandbox separately; never run agent-authored files in the trusted unit-test runner.
4. Fix archived API request body limits, model/search response caps, filesystem symlink/TOCTOU risks.
5. Add Telegram owner identity, idempotency and backup/restore tests.
6. Configure provider-side spend limits/alerts before paid model use.
7. Complete security review, release manifest and backup; only then consider merge. No Railway deployment yet.

## Cross-chat continuity
At session start read `CONTEXT_PROTOCOL.md`, `STATUS.md`, `HANDOFF.md`, `DECISIONS.md`, this file, and newest `CHAT_LOG/` entry. At session end commit updated status/handoff/next execution and dated log. Continuous automatic capture is not active until deployed server-side runtime implements it.

## Deployment gates
- Railway project exists but no service, persistent volume, or deployment.
- Owner-approved combined ceiling: up to USD 15/month total for Railway + API; no separate sublimits approved.
- Provider-side limits/alerts required before paid API use.
- Never send secrets in chat; use Railway Variables.
- No live API calls, Telegram notifications, sales, or revenue are confirmed.
