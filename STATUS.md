# SKYNET 0.4.0 — live status

Updated 2026-12-18.

Legend: [x] verified; [~] partial; [ ] not done.

## Verified foundation
- [x] Original archive 0.3.0 verified: ZIP integrity; 47/47 manifest hashes; 25/25 isolated tests.
- [x] Two different 0.3.0 implementations reconciled and preserved; security branch kept separate from main.
- [x] Atomic stale-job recovery and atomic task claim implemented.
- [x] Lease renewal method and worker heartbeat implemented; active tasks renew every 30 minutes against a two-hour lease.
- [x] SQLite default moved to `/data/skynet.sqlite3`; Docker prepares the directory. Railway persistent volume is not provisioned.
- [x] Model response limited to 2 MiB; regression coverage passed in CI.
- [x] Atomic SQLite spend reservations integrated into the actual runtime model client before network I/O.
- [x] Reservation denial prevents network request; successful calls settle usage; failed/oversized/invalid responses release reservation.
- [x] Missing provider usage is conservatively recorded at reserved estimate, not zero.
- [x] Cross-chat recovery protocol, durable decisions, and dated chat log added.

## Latest CI evidence
- Run 49 SUCCESS — guarded model spend integration and transport handling: https://github.com/bramanproject/Skynet/actions/runs/50162007666
- Runs 53–56 SUCCESS — documentation checkpoint updates.
- Run 57 SUCCESS — lease renewal store method: https://github.com/bramanproject/Skynet/actions/runs/50162242057
- Run 58 SUCCESS — worker heartbeat integration: https://github.com/bramanproject/Skynet/actions/runs/50162261664
- Run 59 SUCCESS — lease renewal regression tests: https://github.com/bramanproject/Skynet/actions/runs/50162281247
- Latest verified code test commit: `b24112f78a26eb3323e587e0d8cbdc6b0c2f80c0`. Documentation commits after this must also be checked for CI.

## Remaining blockers
- [ ] SSRF/redirect/DNS/IP hardening for external fetch.
- [ ] Audit archive tools for arbitrary code execution and path traversal.
- [ ] Add provider-side spending limits/alerts; local reservations are estimates, not hard provider caps.
- [ ] Full security/integration suite, release manifest, and ZIP backup.
- [ ] Merge to main only after security review and green CI.
- [ ] Railway service + persistent volume deployment.
- [ ] Model and Telegram secrets configured in Railway; no secrets in chat/Git.
- [ ] 24/7 soak test, pause/kill control, restart recovery, scheduled reports.

## Reality check
Main is unchanged. No Railway service is deployed. No API key or Telegram token is configured. No background autonomy, customer transactions, or revenue are confirmed.

Archive tools must not be copied blindly: model-authored Python execution through a test runner and unsafe redirects were previously identified. The local spend ledger is not a provider hard cap.
