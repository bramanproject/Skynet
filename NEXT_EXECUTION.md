# NEXT EXECUTION — reconciliation and safe runtime

## Completed and verified 17.12.2026
- Located the owner's uploaded `SKYNET-0.3.0-autonomy-candidate.zip` in the private GitHub repo.
- Verified ZIP integrity, SHA-256, 47/47 manifest hashes and 25/25 tests in isolated GitHub Actions.
- Preserved the original ZIP and extracted copy under `reconciliation/`.
- Compared the archived autonomy runtime with the newer minimal `skynet_runtime/` implementation.
- Fixed current main CI discovery from repository root to `tests/`; current runtime CI now passes 5/5 tests.
- Wrote `reconciliation/RECONCILIATION-2026-12-17.md`.

## Completed in security-hardening-current on 18.12.2026
- Implemented conservative two-hour recovery for abandoned `running` jobs and atomic SQLite job claiming.
- Added a regression test for stale-job recovery.
- Changed default SQLite path to `/data/skynet.sqlite3`; Docker image prepares `/data`. A Railway persistent volume is still required for actual durability.
- These changes are committed to the dedicated branch. CI for the latest commits has not yet been verified.

## Next actions — executor owns these
1. Verify the nested historical snapshot manifest and determine its baseline version.
2. Dedicated branch `reconcile/0.4.0-security-hardening-current` has been created from current main. Prepare a file-by-file merge plan there; do not overwrite either 0.3.0 implementation.
3. Harden archive runtime: Python test execution sandbox, persistent workspace strategy, redirect-safe fetch allowlist, HTTP request body limit, Telegram owner binding, task recovery/idempotency, accurate budget reservations.
4. Implement model router according to `MODEL_ROUTING.md`: deterministic → optional free provider → GPT-6 Luna → Terra/Sol → Astra, with explicit spend approval and no silent paid fallback.
5. Run legacy 25 tests + current runtime tests + new security/integration tests; preserve exact CI evidence.
6. Update HANDOFF, CHANGELOG, CHAT_LOG and release manifest after the merge; assign a new release number (proposed 0.4.0).

## Deployment gates
- Railway project exists but has no service/deployment.
- Owner-approved combined ceiling: up to $15/month total for Railway + API. Proposed $5/$10 split is not yet a separate hard cap. Configure provider-side alerts/limits before enabling paid use.
- Do not ask the owner to send secrets in chat. Later, ask only for required actions: add API key / Telegram token in Railway Variables and create Telegram bot if still not done.
- No deployment, API calls, Telegram notifications, sales or revenue are confirmed yet.
