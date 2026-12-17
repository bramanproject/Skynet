# SKYNET 0.4.0 — live status

Updated 2026-12-18.

Legend: [x] verified; [~] partial; [ ] not done.

## Verified foundation
- [x] Original archive 0.3.0 verified: ZIP integrity; 47/47 manifest hashes; 25/25 isolated tests.
- [x] Two different 0.3.0 implementations reconciled and preserved; security branch kept separate from main.
- [x] Atomic stale-job recovery, atomic task claim, and 30-minute active-task lease heartbeat implemented.
- [x] SQLite default moved to `/data/skynet.sqlite3`; Docker prepares the directory. Railway persistent volume is not provisioned.
- [x] Model response limited to 2 MiB.
- [x] Atomic SQLite spend reservations integrated into the actual runtime model client before network I/O.
- [x] Reservation denial prevents network request; successful calls settle usage; failed/oversized/invalid responses release reservation.
- [x] Cross-chat recovery protocol, durable decisions, and dated chat log added.
- [x] Added reusable `skynet_runtime/safe_fetch.py`: strict HTTPS host allowlist, DNS public-IP validation, pinned-IP TCP connection with TLS hostname verification, manual redirect validation per hop, timeout and streamed response-size limits.
- [x] Safe-fetch tests cover public IP pinning, private IP rejection, redirect allowlist enforcement, per-hop DNS validation, and oversized Content-Length.
- [x] Wrote `reconciliation/ARCHIVE_TOOL_SECURITY_AUDIT_2026-12-18.md` with findings and mitigation requirements.

## Latest CI evidence
- Run 49 SUCCESS — guarded model spend integration: https://github.com/bramanproject/Skynet/actions/runs/50162007666
- Run 57 SUCCESS — lease renewal store: https://github.com/bramanproject/Skynet/actions/runs/50162242057
- Run 58 SUCCESS — worker heartbeat: https://github.com/bramanproject/Skynet/actions/runs/50162261664
- Run 59 SUCCESS — lease renewal regression tests: https://github.com/bramanproject/Skynet/actions/runs/50162281247
- Run 65 SUCCESS — safe fetch implementation: https://github.com/bramanproject/Skynet/actions/runs/50162553975
- Run 66 SUCCESS — safe fetch security tests: https://github.com/bramanproject/Skynet/actions/runs/50162579983

## Remaining blockers
- [ ] Wire safe fetch into a reviewed runtime tool; archived ToolRunner remains unchanged and must not be enabled as-is.
- [ ] Disable archived `run_tests` until tests run inside a real isolated sandbox; current implementation can execute model-authored Python.
- [ ] Harden archived API request body limits and bound model/search response reads.
- [ ] Close filesystem symlink/TOCTOU race risks in archive tool runner.
- [ ] Add provider-side spending limits/alerts; local reservations are estimates, not hard provider caps.
- [ ] Add Telegram owner identity tests, idempotency/backup restore tests, complete security suite and release backup.
- [ ] Merge to main only after security review and green CI.
- [ ] Railway service + persistent volume deployment; model/Telegram secrets configured only in Railway.
- [ ] 24/7 soak test, pause/kill control, restart recovery, scheduled reports.

## Reality check
Main is unchanged. No Railway service is deployed. No API key or Telegram token is configured. No background autonomy, customer transactions, or revenue are confirmed.

The safe-fetch module is implemented and CI-tested but is not yet wired into the archived ToolRunner or a live runtime tool. The archived tools remain blocked from deployment.
