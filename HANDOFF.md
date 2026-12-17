# SKYNET — HANDOFF — 18.12.2026

## First action for any new chat/model
Read `CONTEXT_PROTOCOL.md`, `STATUS.md`, this file, `NEXT_EXECUTION.md`, `DECISIONS.md`, and the latest `CHAT_LOG/` entry. Then inspect the current branch HEAD and latest Actions result. GitHub is the canonical source of truth; do not rely on partial chat history or ask the owner to restate requirements.

## Owner intent and working rules
Build a genuinely autonomous server-side system that researches, develops, tests, performs approved reversible work, keeps durable history, and reports through Telegram. Minimize recurring owner effort; do not shift daily routine or niche selection back to the owner. Income goals are targets, not forecasts. Music label/video work is not the current priority.

The owner may simply say “Продолжай”; the executor should take the next incomplete item from `NEXT_EXECUTION.md`. Explain owner actions plainly and only when genuinely blocking. Never claim code is tested, deployed, connected, running, or earning money without evidence.

## Durable context protection
- `CONTEXT_PROTOCOL.md`: exact recovery procedure for a new chat and end-of-session checkpoint.
- `DECISIONS.md`: durable owner decisions and constraints.
- `CHAT_LOG/2026-12-18.md`: current session record.
- Every meaningful session must update `STATUS.md`, `HANDOFF.md`, `NEXT_EXECUTION.md`, and append a dated chat log.
- Automatic continuous capture is NOT implemented yet; it will require the deployed server runtime. Until then, checkpoints are committed explicitly.

## Current branch and engineering state
Repository: private `bramanproject/Skynet`.
Working branch: `reconcile/0.4.0-security-hardening-current`.
Do not modify `main` or merge until security review and CI gates pass.

### Spend guard — implemented, CI verified
- Runtime imports `skynet_runtime/model_guarded.py`, not the older unguarded model client.
- Before network I/O, it checks positive pricing and active budget/call limits, estimates input using UTF-8 byte count, and reserves the maximum configured output allowance in SQLite.
- Reservation denial means no network request. Success settles usage; missing provider usage records the reservation estimate rather than zero; failures release the reservation.
- CI run 49 SUCCESS: https://github.com/bramanproject/Skynet/actions/runs/50162007666

### Task lease renewal — implemented, CI verified
- `Store.renew_job_lease(job_id)` updates the lease only while the job remains `running`.
- Worker heartbeat renews active tasks every 30 minutes; stale-job recovery remains at two hours.
- CI runs 57, 58, 59 SUCCESS:
  - https://github.com/bramanproject/Skynet/actions/runs/50162242057
  - https://github.com/bramanproject/Skynet/actions/runs/50162261664
  - https://github.com/bramanproject/Skynet/actions/runs/50162281247

### Safe HTTPS fetch primitive — implemented, CI verified, not yet integrated
- Added `skynet_runtime/safe_fetch.py`.
- Strict HTTPS-only, standard port, exact hostname allowlist, no embedded credentials.
- Resolves hostname and rejects non-public/reserved answers; connects to the validated IP directly while preserving TLS hostname verification.
- Redirects are handled manually and each hop repeats allowlist and DNS/IP validation.
- Content-Length and streamed response bytes are bounded; timeout is enforced.
- CI runs 65 and 66 SUCCESS:
  - https://github.com/bramanproject/Skynet/actions/runs/50162553975
  - https://github.com/bramanproject/Skynet/actions/runs/50162579983
- This helper is not yet called by the archived ToolRunner or live runtime.

## Archived autonomy security audit
Findings are recorded in `reconciliation/ARCHIVE_TOOL_SECURITY_AUDIT_2026-12-18.md`.
Critical blocker: archived `run_tests` executes unittest discovery in the same workspace where the agent can write Python files. Disable it until a genuine sandbox exists.
Other blockers: redirect/DNS-rebinding gap in `fetch_url`; third-party `web_fetch` SSRF boundary; unbounded API request body; unbounded model/search response reads; filesystem TOCTOU risks; non-atomic archive spend guard.

## Infrastructure and budget
- Railway project `Skynet` exists, production environment ID `c40d6961-9c52-47e8-a38d-6c2e5c4c2df5`; no service, volume, or deployment.
- Owner-approved ceiling: up to USD 15/month combined Railway + model API. Proposed $5/$10 split is not separately approved.
- No API key, Telegram token, Railway Variables, or live worker. Never ask for secrets in chat; later add them only through Railway Variables.
- No deployed runtime, connected model/Telegram, 24/7 operation, sales, or revenue.

## Next work
1. Integrate safe fetch only through a reviewed runtime interface; keep archived ToolRunner disabled until hardened.
2. Disable archived `run_tests` and design an isolated sandbox before allowing any model-authored code execution.
3. Fix API body and model/search response limits, then filesystem race defenses.
4. Add Telegram owner identity, idempotency and backup/restore tests.
5. Configure provider-side spend limits/alerts, complete security review, then consider merge and Railway deployment.
