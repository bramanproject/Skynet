# SKYNET 0.4.0 — live status

Updated 2026-12-18.

Legend: [x] verified; [~] partial; [ ] not done.

## Verified foundation
- [x] Original archive 0.3.0 verified: ZIP integrity; 47/47 manifest hashes; 25/25 isolated tests.
- [x] Two different 0.3.0 implementations reconciled and preserved; security branch kept separate from main.
- [x] Atomic stale-job recovery and claim implemented; earlier branch CI passed.
- [x] SQLite default moved to `/data/skynet.sqlite3`; Docker prepares the directory. Railway persistent volume is not provisioned.
- [x] Model response limited to 2 MiB; regression coverage passed in CI.
- [x] Atomic SQLite spend reservation methods implemented and tested.
- [x] Guarded model client now reserves budget/call capacity BEFORE network I/O; denied reservations prevent the request.
- [x] Runtime entry point imports the guarded client (not the older unguarded client).
- [x] Failed/oversized/invalid model responses release reservations; successful responses settle reservations into usage records.
- [x] Missing provider usage is conservatively recorded at the reserved estimate, not as zero.
- [x] Cross-chat recovery protocol, durable decisions, and dated chat log added.

## Latest CI evidence
- Run 46 SUCCESS — guarded client added: https://github.com/bramanproject/Skynet/actions/runs/50161923710
- Run 47 SUCCESS — runtime wired to guarded client: https://github.com/bramanproject/Skynet/actions/runs/50161941149
- Run 48 FAILURE — expanded regression tests exposed raw transport exception handling; corrected in next commit.
- Run 49 SUCCESS — transport exception normalization: https://github.com/bramanproject/Skynet/actions/runs/50162007666
- Docs-only runs 50/51 and later commits must be checked for latest branch status; run 51 was queued at last inspection.

## Remaining blockers
- [ ] Lease heartbeat/renewal for long tasks (current 2-hour lease can reclaim a legitimately long-running task).
- [ ] SSRF/redirect/DNS/IP hardening for external fetch.
- [ ] Audit archive tools for arbitrary code execution and path traversal.
- [ ] Add provider-side spending limits/alerts; local reservations are estimates, not hard provider caps.
- [ ] Full security/integration suite and release manifest/ZIP backup.
- [ ] Merge to main only after security review and green CI.
- [ ] Railway service + persistent volume deployment.
- [ ] Model and Telegram secrets configured in Railway; no secrets in chat/Git.
- [ ] 24/7 soak test, pause/kill control, restart recovery, scheduled reports.

## Reality check
Main is unchanged. No Railway service is deployed. No API key or Telegram token is configured. No background autonomy, customer transactions, or revenue are confirmed.

Archive tools must not be copied blindly: model-authored Python execution through a test runner and unsafe redirects were previously identified. The local spend ledger is not a provider hard cap.
