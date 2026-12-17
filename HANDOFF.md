# SKYNET — HANDOFF — 18.12.2026

## First action for any new chat/model
Read `CONTEXT_PROTOCOL.md`, `STATUS.md`, this file, `NEXT_EXECUTION.md`, `DECISIONS.md`, and the latest `CHAT_LOG/` entry. Then inspect the current branch HEAD and latest Actions result. GitHub is the canonical source of truth; do not rely on partial chat history or ask the owner to restate recorded requirements.

## Owner intent and working rules
Build a genuinely autonomous server-side system that researches, develops, tests, performs approved reversible work, keeps durable history, and reports through Telegram. Minimize recurring owner effort; do not shift daily routine or niche selection back to the owner. Income goals are targets, not forecasts. Music label/video work is not the current priority.

The owner may simply say “Продолжай”; the executor should take the next incomplete item from `NEXT_EXECUTION.md`. Explain owner actions plainly and only when genuinely blocking. Never claim code is tested, deployed, connected, running, or earning money without evidence.

## Durable context protection
- `CONTEXT_PROTOCOL.md`: exact recovery procedure for a new chat and end-of-session checkpoint.
- `DECISIONS.md`: durable owner decisions and constraints.
- `CHAT_LOG/2026-12-18.md`: current session record.
- Every meaningful session must update `STATUS.md`, `HANDOFF.md`, `NEXT_EXECUTION.md`, and append a dated chat log.
- Automatic continuous capture is NOT implemented yet; it will require the deployed server runtime. Until then, checkpoints are committed explicitly at session end.

## Current branch and engineering state
Repository: private `bramanproject/Skynet`.
Working branch: `reconcile/0.4.0-security-hardening-current`.
Do not modify `main` or merge until security review and CI gates pass.

### Spend-guard integration — implemented, CI verified
- Added `skynet_runtime/model_guarded.py`.
- Runtime `main.py` imports `OpenAICompatibleClient` from `model_guarded`, not the legacy unguarded `model.py`.
- Before network I/O, it checks positive pricing, positive budget/call caps, estimates input cost using UTF-8 byte count and reserves the maximum configured output allowance in SQLite.
- If reservation is denied, no network request is made.
- On success, reservation is settled to actual usage; if provider usage is absent, the reservation estimate is recorded rather than zero.
- On failure, oversized response, or malformed response, reservation is released.
- CI run 49 SUCCESS on commit `209f06856c57e6af7b138a169f71f0f59a2b672e`: https://github.com/bramanproject/Skynet/actions/runs/50162007666
- Run 48 failed on the preceding revision due to transport exception handling; run 49 contains the correction and passed.

Important: local estimated accounting is not a hard provider billing cap. Provider-side spend limits/alerts remain required before enabling paid API use.

## Existing security branch changes
- SQLite stale-job recovery after a two-hour lease; atomic claim using `BEGIN IMMEDIATE`. No heartbeat yet, so tasks longer than the lease are a risk.
- DB default is `/data/skynet.sqlite3`; Docker creates `/data`. Railway persistent volume not attached.
- Response body capped at 2 MiB.
- Spend reservation storage and guarded model client integrated.
- Tests cover queue lifecycle, stale recovery, pause, budget guards, response cap, reservation denial/no network, cleanup on failure, success settlement, and store reservation accounting.

## Infrastructure and budget
- Railway project `Skynet` exists, production environment ID `c40d6961-9c52-47e8-a38d-6c2e5c4c2df5`; no service, volume, or deployment.
- Owner-approved ceiling: up to USD 15/month combined Railway + model API. Proposed $5/$10 split is not separately approved.
- No API key, Telegram token, Railway Variables, or live worker. Never ask for secrets in chat; later add them only through Railway Variables.
- No deployed runtime, connected model/Telegram, 24/7 operation, sales, or revenue.

## Critical blockers before deploy
1. Add lease heartbeat/renewal or bounded task execution with safe lease extension.
2. Harden all external fetches against redirects, DNS rebinding, private/loopback/link-local/reserved IPs, oversized bodies, and timeouts.
3. Audit archive tools: model-authored Python must never be executed by a trusted unittest runner; prevent path traversal and symlink escape.
4. Configure provider-side API spend caps/alerts.
5. Complete integration/security tests, release manifest and backup; then review and merge.
6. Only after gates pass, create Railway service and persistent volume; then connect model and Telegram and run soak tests.

See `reconciliation/RECONCILIATION-2026-12-17.md` for the historical archive comparison.
