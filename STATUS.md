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
- [x] DNS-pinned HTTPS fetch helper implemented and tested: allowlist, public-IP validation, pinned connection, TLS hostname verification, per-hop redirect validation, timeout and response caps.
- [x] Added `SafeFetchTool` runtime wrapper and `fetch_url` job type.
- [x] Added owner-only Telegram `/fetch <https-url>` command. The tool fails closed when `SKYNET_FETCH_ALLOWED_HOSTS` is empty; only exact configured hosts are accepted.
- [x] Added tests for safe-fetch allowlist behavior and empty-allowlist fail-closed behavior.
- [x] Archived autonomy security audit documented; archived `run_tests` remains prohibited because it can execute model-authored Python.

## Latest CI evidence
- Run 59 SUCCESS — lease heartbeat tests: https://github.com/bramanproject/Skynet/actions/runs/50162281247
- Run 66 SUCCESS — safe fetch security tests: https://github.com/bramanproject/Skynet/actions/runs/50162579983
- Run 72 SUCCESS — documentation checkpoint: https://github.com/bramanproject/Skynet/actions/runs/50162795647
- Runs 73–80 SUCCESS — safe-fetch runtime wiring, configuration, Telegram command, documentation, and tests. Latest run 80: https://github.com/bramanproject/Skynet/actions/runs/50217324657
- Latest verified code/test commit: `e7b51e0ad8e63a0cf6758084c818d5a98d76c5e3`.

## Remaining blockers
- [ ] LLM cannot invoke tools autonomously yet; `/fetch` is owner-triggered only.
- [ ] Build a narrow model tool-calling loop with strict schemas, per-tool authorization, bounded iterations, and no generic shell/Python tool.
- [ ] Disable archived `run_tests` until a real isolated sandbox exists; do not import archived ToolRunner as-is.
- [ ] Harden archived API request body limits, model/search response reads, and filesystem symlink/TOCTOU operations.
- [ ] Add Telegram owner identity tests, idempotency and backup/restore tests.
- [ ] Configure provider-side spending limits/alerts; local reservations are estimates, not hard provider caps.
- [ ] Complete security review, release manifest and backup; merge only after all gates pass.
- [ ] Railway service + persistent volume deployment; model/Telegram secrets configured only in Railway.
- [ ] 24/7 soak test, restart recovery, scheduled reports.

## Reality check
Main is unchanged. No Railway service is deployed. No API key or Telegram token is configured. No autonomous background work, customer transactions, or revenue are confirmed.

Safe fetch is integrated as a restricted owner-triggered runtime tool, but the LLM cannot yet call it independently. The fetch allowlist is empty by default.
