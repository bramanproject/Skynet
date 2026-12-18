# SKYNET — HANDOFF — 18.12.2026

## First action for any new chat/model
Read `CONTEXT_PROTOCOL.md`, `STATUS.md`, this file, `NEXT_EXECUTION.md`, `DECISIONS.md`, and the latest `CHAT_LOG/` entry. Then inspect the current branch HEAD and latest Actions result. GitHub is the canonical source of truth; do not rely on partial chat history or ask the owner to restate requirements.

## Owner intent and working rules
Build a genuinely autonomous server-side system that researches, develops, tests, performs approved reversible work, keeps durable history, and reports through Telegram. Minimize recurring owner effort; do not shift daily routine or niche selection back to the owner. Income goals are targets, not forecasts. Music label/video work is not the current priority.

The owner may simply say “Продолжай”; the executor should take the next incomplete item from `NEXT_EXECUTION.md`. Never claim code is tested, deployed, connected, running, or earning money without evidence.

## Durable context protection
- `CONTEXT_PROTOCOL.md`: exact recovery procedure for a new chat and end-of-session checkpoint.
- `DECISIONS.md`: durable owner decisions and constraints.
- `CHAT_LOG/2026-12-18.md`: current session record.
- Every meaningful session must update `STATUS.md`, `HANDOFF.md`, `NEXT_EXECUTION.md`, and append a dated chat log.
- Automatic continuous capture is NOT implemented yet. Until server deployment, checkpoints are committed explicitly at the end of meaningful sessions.

## Current branch and engineering state
Repository: private `bramanproject/Skynet`.
Working branch: `reconcile/0.4.0-security-hardening-current`.
Main remains untouched; do not merge before security gates pass.

### Model spend guard
- Actual runtime imports `skynet_runtime/model_guarded.py`.
- It reserves estimated spend/call allowance in SQLite before network I/O, settles successful usage, releases reservations on failure.
- Local estimates are not provider hard caps; configure provider-side spend limits before paid API use.
- CI run 49 SUCCESS: https://github.com/bramanproject/Skynet/actions/runs/50162007666

### Task lease heartbeat
- `Store.renew_job_lease(job_id)` updates lease only for running jobs.
- Worker renews active task every 30 minutes; two-hour stale recovery remains.
- CI run 59 SUCCESS: https://github.com/bramanproject/Skynet/actions/runs/50162281247

### Safe fetch — integrated as owner-triggered tool
- `skynet_runtime/safe_fetch.py`: HTTPS-only, exact host allowlist, DNS public-IP validation, direct pinned-IP connection, TLS hostname verification, manual per-hop redirect validation, timeout and body limits.
- `skynet_runtime/safe_fetch_tool.py`: restricted wrapper.
- `Agent.run_job` supports the explicit `fetch_url` job kind.
- Telegram `/fetch <https-url>` enqueues this job; Telegram sender must be in numeric owner allowlist.
- Configure `SKYNET_FETCH_ALLOWED_HOSTS` as comma-separated exact hostnames. Empty by default, so fetch fails closed.
- This is NOT yet autonomous model tool calling. The model cannot decide to invoke fetch on its own.
- CI runs 73–80 SUCCESS; latest run 80: https://github.com/bramanproject/Skynet/actions/runs/50217324657

## Archived autonomy security audit
See `reconciliation/ARCHIVE_TOOL_SECURITY_AUDIT_2026-12-18.md`.
Critical blocker: archived `run_tests` executes unittest discovery in a workspace where the agent can write Python files. Do not enable it until a genuine isolated sandbox exists. Other blockers include redirect/DNS-rebinding gap, unbounded API request body and model/search responses, and filesystem TOCTOU risks.

## Infrastructure and budget
- Railway project `Skynet` exists; no service, volume, or deployment.
- Owner-approved ceiling: up to USD 15/month combined Railway + model API. No separate sublimits approved.
- No API key, Telegram token, Railway Variables, or live worker. Never ask for secrets in chat; later enter them only through Railway Variables.
- No deployed runtime, connected model/Telegram, 24/7 operation, sales, or revenue.

## Next work
1. Implement narrow LLM tool-calling for the safe fetch tool only: strict JSON schema, max tool calls/turn, URL length and host allowlist enforcement, bounded result tokens, audit events. No shell, arbitrary Python, filesystem write, or generic URL fetch tool.
2. Add unit tests proving disallowed hosts, malformed tool calls, iteration limits and disabled allowlist never cause network access.
3. Keep archived `run_tests` disabled; design a separate isolated code sandbox only after tool-calling security review.
4. Fix archived API body and model/search response limits, filesystem race defenses, Telegram owner tests, idempotency and backup/restore.
5. Configure provider-side spending limits/alerts, complete security review, then consider merge and deployment.
