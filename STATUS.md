# SKYNET 0.4.0 — live status

Updated 2026-12-18.

Legend: [x] verified; [~] partial; [ ] not done.

- [x] Archive 0.3.0 verified: 47/47 manifest hashes; 25/25 isolated tests.
- [x] Two 0.3.0 implementations reconciled; separate security branch created.
- [x] Atomic stale-job recovery implemented and CI passed.
- [x] SQLite default moved to /data/skynet.sqlite3; Railway volume still not provisioned.
- [x] Model API response limited to 2 MiB; regression test passed in CI run 42.
- [~] Atomic API spend reservations implemented in SQLite and unit-tested. Model client integration is not complete; do not treat budget guard as enforced yet.
- [ ] Lease heartbeat/renewal for long tasks.
- [ ] SSRF/redirect/DNS/IP hardening for external fetch.
- [ ] Audit archive tools for arbitrary code execution and path traversal.
- [ ] Integrate reserved spend guard into model client and add tests.
- [ ] Full security suite, release manifest, changelog, handoff, ZIP backup.
- [ ] Merge to main after green CI and security review.
- [ ] Railway deployment with persistent volume.
- [ ] Model and Telegram setup using Railway secrets.
- [ ] 24/7 soak test, pause/kill control, restart recovery, scheduled reports.

Latest CI: run 40 SUCCESS; run 42 SUCCESS; run 44 SUCCESS (reservation storage tests). Main unchanged. No Railway service deployed. No API key or Telegram token configured.

Do not copy archive tools blindly: model-authored Python execution via test runner and unsafe redirects were previously identified. Local estimated spend is not a provider hard cap; configure provider-side limits separately.