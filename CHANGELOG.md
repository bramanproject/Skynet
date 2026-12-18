# CHANGELOG

## 0.3.0 — 2026-12-17 (current main runtime foundation)
- Added SQLite jobs/events/usage store, daily UTC scheduler, configurable OpenAI-compatible client, daily budget/call guards and Telegram numeric allowlist.
- Added Dockerfile, Railway config, environment template, runtime tests and operator docs.
- This is a separate build from the previously created archive also labelled 0.3.0.
- Current main CI: 5/5 tests passed after fixing unittest discovery to use `tests/`.
- Not deployed, not API-connected, not Telegram-connected, not revenue-generating.

## Reconciliation — 2026-12-17
- Preserved original `SKYNET-0.3.0-autonomy-candidate.zip`; ZIP integrity and 47/47 manifest hashes verified; isolated archived suite 25/25 passed.
- Compared archived autonomy runtime with current main; no merge or deployment.

## 18.12.2026 — capability evolution and service operations policy
- Added `CAPABILITY_EVOLUTION_AND_SERVICE_OPS.md` defining a governed self-improvement lifecycle, capability registry, durable engineering knowledge vs expiring research/news, isolated code changes, review/deploy gates and rollback.
- Added SQLite capability registry, proposal backlog and expiring knowledge store APIs in `skynet_runtime/store.py`; added regression tests for registry lifecycle, reuse, proposal recurrence and knowledge expiry. CI run 128 SUCCESS: https://github.com/bramanproject/Skynet/actions/runs/50220021616.
- Documented future external service/account operations with lawful phone-number use, no KYC/region/anti-abuse evasion, secrets-manager/OAuth requirements, and action-specific owner approval for every payment or subscription.
- Corrected README runtime docs to describe the LLM fetch tool loop rather than the obsolete owner-trigger-only state.
- Hardened malformed model assistant/function response handling and added regression tests after run 114; latest changes await fresh CI.

- Added stale-job recovery, atomic claim, lease renewal and 30-minute active-job heartbeat.
- Set DB default to `/data/skynet.sqlite3`; Railway volume remains required.
- Added atomic SQLite model-call/spend reservations and integrated them into the actual runtime model client.
- Added DNS-pinned HTTPS fetch helper with manual redirect checks, per-hop DNS validation, TLS hostname verification and response caps.
- Exposed safe fetch through an owner-triggered `fetch_url` job and Telegram `/fetch`; exact hostname allowlist is empty by default.
- Added a guarded chat-messages API to the model client; each model request, including tool rounds, reserves usage before provider network I/O.
- Added a narrow LLM tool loop for `fetch_url` only: exact hostname allowlist, URL validation, max two fetch calls per job, bounded rounds/results and audit events. No shell, Python execution, file write or generic fetch tool.
- Added tests for fail-closed allowlist behavior, unlisted hosts, malformed arguments, URL length, call limits, tool-result handoff and guarded tool request construction.
- Run 92 failed on an intermediate commit because an existing test expected RuntimeError while the safe-fetch wrapper exposed SafeFetchError. The wrapper was corrected; fresh CI for current PR head remains pending/unverified.
- Opened draft PR #1 for review/testing; no merge.
- Recorded owner direction to maximize free/public data collection with quota-aware limits, caching, deduplication, provenance and backoff; paid model calls should focus on synthesis/complex reasoning.
- Audited archived autonomy tools and documented critical arbitrary-code-execution, SSRF, request-size, response-size and filesystem race findings.
- No Railway deployment, API credentials, Telegram credentials, or revenue.

## Reconciliation hardening preparation — 2026-12-17
- Created working branch `reconcile/0.4.0-security-hardening-current` from current main.
- Updated HANDOFF, NEXT_EXECUTION and session log with verified archive facts, approved budget ceiling and security blockers.
- Removed one-off diagnostic workflows; retained reproducible archive verification and current CI.
- Latest current-main CI after documentation updates: SUCCESS.


## 2026-12-18 — Telegram control center architecture
- Added CONTROL_CENTER_AND_HUMAN_VERIFICATION.md with the planned Telegram command center, channel-independent backend contracts, voice/transcription guardrails, CAPTCHA human handoff, service/subscription inventory, action-specific payment approvals and future private web app.
- Documented that these features are design requirements only and are not implemented in the current runtime.


## 2026-12-18 — human-verification persistence foundation
- Added a persistent SQLite human_handoffs table and owner-scoped lifecycle methods.
- Handoff records retain only a sanitized HTTPS origin; owner-reported completion is distinct from trusted provider verification.
- Added regression tests for owner isolation, URL sanitization, expiry and provider-confirmed completion. CI pending.

- Hardened human-handoff expiry validation: timezone-aware ISO-8601 only, normalized to UTC, with malformed/naive timestamp regression tests. CI pending.


## 2026-12-18 — natural-language Telegram owner interface foundation
- Telegram accepts ordinary private-chat text from the numeric allowlisted owner and queues it as a model-managed owner_prompt; /run uses the same path.
- Fixed claimed job payload decoding so the worker passes structured dictionaries to the agent.
- Routed job results and errors to the originating allowlisted private chat; kept scheduled reports separate.
- Added manager prompt boundaries and MODEL_CONTROL_PLANE.md for manager/specialist/runtime roles and future model routing.


## 2026-12-18 — parallel company operating model
- Added `PARALLEL_COMPANY_OPERATING_MODEL.md` and `CHAT_LOG/2026-12-18-parallel-company.md`.
- Captured owner direction to operate commercial/revenue and technology/R&D portfolios concurrently, with separate work lanes and resource ceilings.
- Defined a realized-cash finance waterfall and gated, staged reinvestment proposals. Existing combined Railway + model API ceiling remains USD 15/month; no new spend or GPU/server purchase approved.
- Architecture only; no live scheduler, finance ledger, sales pipeline, autonomous departments or revenue implemented/verified.


## 2026-12-18 — finance ledger foundation
- Added evidence-gated SQLite cash ledger with integer minor-unit amounts, currency, inflow/outflow direction and pending/confirmed/voided lifecycle.
- Added Store methods and regression tests; pending entries are excluded from realized cash summaries until evidence-backed confirmation.
- CI run 192 passed for the Store implementation and run 193 passed with ledger tests. Run 194 passed for the additional ASCII currency validation change: https://github.com/bramanproject/Skynet/actions/runs/50225726078.
- No live bank/payment connection or revenue collection is implemented; no spending authority or GPU/server purchase is approved.

## 2026-12-18 — parallel company scheduler and investment gates
- Added persistent commercial/technology/core workstream records and investment proposal lifecycle with explicit owner decision.
- Extended jobs with work lanes, priorities, workstream references and idempotency keys; added additive migration for existing SQLite databases.
- Added atomic lane-capacity scheduling and a four-worker runtime pool, reserving two slots for commercial work while commercial tasks are queued.
- Added tests for portfolio persistence, proposal approval boundaries and commercial queue protection. Run 206 exposed an incorrect test expectation; corrected in fd217e7, with CI run 212 SUCCESS. Additional migration/concurrent-claim tests were added in e0e89c9; CI run 213 pending.

- Routed owner Telegram prompts into the core lane and safe-fetch jobs into the research lane; added message-derived idempotency keys and replay regression coverage. CI run 214 SUCCESS on commit 94bc1c5.

## 2026-12-18 — owner task controls
- Persisted Telegram owner IDs on jobs and added indexed owner-scoped task history.
- Added queued-only owner cancellation; running tasks cannot be cancelled yet.
- Added private Telegram /tasks and /cancel <id> commands plus ownership and command tests. CI run 215 exposed a test setup-order issue; corrected in a1d24e0. CI run 216 SUCCESS on commit a1d24e0.



## Commercial reserve correction and owner reporting — 2026-12-18
Owner requests a consolidated checklist after each substantial checkpoint. Distinguish implemented, tested and live capabilities; no invented completion percentage. Fixed scheduler so two of four slots remain available to commercial jobs even before they arrive, rather than only when commercial jobs are already queued. This deliberately leaves capacity idle if only noncommercial work exists. Added regression test in 796fdb5; CI not yet verified. Next: verify CI, then read-only portfolio reporting and restart/cancellation race tests. No deployment or budget change.


## Scheduler, owner reporting, commercial review checkpoint — 2026-12-18
- Previous strict commercial reserve checkpoint passed: run 50227737696.
- Replaced fixed 100-row candidate window with SQL eligibility filtering, enforced active workstreams for linked claims, serialized idempotent enqueue across independent database connections; unknown workstream IDs rejected.
- Added /company aggregate workstream/task/investment counters, /investments read-only summaries, /finance USD|RUB|EUR confirmed-cash-only report and positive-ID cancellation validation. All commands retain private allowlisted owner authentication. CI run 50228188899 passed including six new tests.
- Added monotonic lease_generation claim fencing to prevent an expired worker from renewing, completing or failing a job reclaimed by another worker. The worker discards stale completion/failure before Telegram delivery. This does not eliminate duplicate model calls after a lease expires or guarantee notification delivery. Existing running work is not forcibly stopped by pausing its workstream. One existing test initially omitted the new required generation argument; corrected in d734d65, CI run 50228403317 passed.
- Added /opportunity <https-url> and opportunity_review job in the revenue lane. SafeFetchTool fetches explicitly allowlisted public pages; a bounded model request reviews demand, economics, risks and an internal experiment with fetched text as untrusted data. No external outreach, sales, payments or automatic business discovery; a report is a hypothesis, not a verified lead or revenue. The URL remains in the durable job payload, result includes source domain; raw evidence is not separately archived. Five additional tests in 98f1ff6 and 700efa3; latest combined CI run 50228524546 pending when first checked.
- Decisions: strict commercial reserve remains two of four workers; read-only finance supports USD/RUB/EUR only. Investment reports are summaries, not exact approval interface. No new spending or deployment authorized.
- Next: confirm combined CI, implement persisted commercial opportunity discovery/evidence lifecycle and scheduled source collection; reconcile five docs-only main-side commits before pilot, add restart/notification reliability and live smoke test. Keep commercial and security tracks parallel. Full consolidated checklist at substantial checkpoints. No live Railway/Telegram/revenue. No archive ZIP updated.

Verification update: GitHub Actions run 50228524546 on code commit 700efa3de4a46a78e8c75f5fe54c827630ee30a5 completed SUCCESS; logs confirm 77 tests in 1.554 seconds, OK. https://github.com/bramanproject/Skynet/actions/runs/50228524546. This confirms the automated suite, not live deployment.


## Owner interaction isolation and multi-channel control — 2026-12-18
- Owner asks that Telegram dialogue not interrupt autonomous company work, and that Telegram not be the only eventual interface. Implemented strict worker partition in runtime: 2 commercial (revenue/delivery combined), 1 owner/core, 1 background (operations/engineering/research). Capacity remains idle if the relevant group is empty. Four workers total; no increase in spending authorized. Model API daily budget remains shared; independent compute slots do not guarantee provider availability or instant responses.
- Added internal OwnerControl service with allowlisted stable numeric owner ID, channel-scoped idempotency, validation, private Telegram destination checks and owner-scoped result retrieval. Telegram now uses this service for ordinary owner prompts; /result retrieves saved results even after a notification failure. Web/mobile/desktop labels are internal integration foundations, not deployed or independently authenticated endpoints. Future adapters must establish authenticated owner identity server-side; never trust user-supplied owner IDs.
- Added bounded dialogue context from up to three prior completed owner prompts (600 chars user, 800 chars assistant per turn), same owner across channels, earlier job IDs only. Stored replies are context, not proof or instructions to replay actions. Relevant context is passed to the configured model provider; no long-term semantic memory or retention/deletion UI implemented.
- CI run 50229336907 SUCCESS on 5089076 (partition, shared control, result tests). History implementation CI 50229434876 SUCCESS; combined new history test run 50229461405 pending when checked. Nine code/test commits this cycle. No live server, no Telegram connection, no web application, no actual revenue. PR #1 remains dirty/unmergeable; reconcile branch before release. Next: verify combined CI; build configured scheduled commercial evidence collection and pilot deployment gates. No ZIP update.

Verification: combined code checkpoint 30c7e4cce54c3a5c7fdec00fa7ce80ede6f01a1d passed all 83 tests (GitHub Actions logs: Ran 83 tests in 8.068s, OK). https://github.com/bramanproject/Skynet/actions/runs/50229461405. Automated verification only; live deployment remains unverified.


## Deployment preparation — 2026-12-18
- Reconciled main ancestry by a two-parent merge commit c1334d5de5e09a66c7964db7e4e70ca47866b5eb, retaining reviewed working tree. Five main-side commits were documentation only; additions already present and branch guidance superseded. No force push, main unchanged. PR #1 now mergeable, behind main 0.
- Added opt-in SKYNET_COMMERCIAL_SOURCES (up to three configured HTTPS sources, daily UTC schedule, allowlist validation, no query/fragment, disabled without configured model and positive budgets, persistent per-day/source idempotency). Scheduled reviews use revenue lane and send owner reports. Not autonomous source discovery. CI 50230266176 confirmed 87 tests OK.
- Railway existing Skynet project c40d6961-9c52-47e8-a38d-6c2e5c4c2df5, production environment 6289470e-3ed0-4986-8c13-af0b38deef85: trial, $5 credits, $0 current bill, no paid plan. Staged empty skynet-runtime service 1811f844-2be4-45c3-9fbe-0a831f306e2c and 500 MB skynet-data volume mounted /data, patch dfc38f57-20fe-467c-8918-8bace2205e32. Source attachment failed because Railway GitHub account not linked. No deployment or accept-deploy called. User must authorize Railway GitHub connection before source attachment; no secrets in chat. Keep spending ceiling unchanged. No live runtime or confirmed revenue.


## Pilot readiness and owner UI checkpoint — 2026-12-18
- Verified PR #1 clean/mergeable; main remains ea6ac898, working branch is actively updated. Owner was viewing main in GitHub mobile UI; direct working-branch link shared. Owner requests numbered consolidated status table with explicit colored status labels, not just recent changes.
- Railway readback: skynet-runtime and /data volume still staged; source null, no deployment. Owner screenshot shows Configure GitHub App. Owner must authorize Railway's GitHub link and grant only Skynet repo access; no new project or deploy yet.
- Hardened environment parsing against NaN/Infinity and malformed owner IDs; added funded_model_ready. Daily research now skips when budget/model is disabled or paused, and catches up after the scheduled UTC hour. CI for code b31a0df passed.
- Added isolated Docker smoke job to CI: build image, run without network/secrets, check SQLite startup event and zero queued jobs, recreate container with same volume and verify persisted state. Added config regression test in 8090d61. Combined CI 50232007322/50232012233 pending at first check; do not claim container smoke success before observed.
- No live Railway, external API or Telegram operation; no paid deployment. Next: verify CI, attach pinned tested source when owner grants GitHub access, configure secrets in Railway, confirm pilot deployment. Existing budget ceiling unchanged.

Verified CI: runs 50232007322 and 50232012233 on code commit 8090d61d1dfd71fda2f10440a0d5bb3eb43e75d5 succeeded: all 88 Python tests and isolated Docker startup/recreation smoke test with retained SQLite volume. https://github.com/bramanproject/Skynet/actions/runs/50232012233. Railway itself remains untested and undeployed.


## 2026-12-18 — source attachment and independent review
- Owner completed Railway GitHub authorization; staged attachment succeeded and readback confirms repo bramanproject/Skynet, active engineering branch, pinned tested SHA 8090d61d1dfd71fda2f10440a0d5bb3eb43e75d5, /data volume 500 MB, patch 8 changes, non-destructive. No deployment accepted, no live service, no API/Telegram keys verified. Explicit owner confirmation required for apply/deploy.
- Owner asks for independent Astra review via Sintx AI. Added REVIEW_START_HERE.md as concise current snapshot and audit brief. Read-only access or sanitized selected export only; never publish private repo or share secrets. External model's advice is a proposal until verified and approved. Continuous full-chat capture is not implemented; repository retains curated checkpoints.
- Next: ask owner for explicit consent to initial no-API Railway pilot, verify live startup and volume, then guide secure model/Telegram setup and spend limits. Keep main and pinned source unchanged until review/testing gates.


## First Railway pilot — 2026-12-18
Owner explicitly approved initial server deployment without paid model API. Railway committed the staged service + volume; deployment 3de0ce64-8a12-4b78-88c7-d60783c4b0b8 initially showed SUCCESS but runtime logs and later status confirmed CRASHED: sqlite3.OperationalError: unable to open database file. Volume mounted at /data; image user 10001 could not access the mounted directory. This is a live failure, not a successful runtime. No public domains/proxies; no configured variables. Railway config pin 8090d61, actual initial deployment metadata 167d2f4; compare confirmed only documentation changes between those commits. Do not infer deployment SHA from source pin alone.
Fix committed at 4670e0d75ecb5c13008bc94b338f093933e712e1: initialize only mounted /data ownership/mode via fd with O_NOFOLLOW; drop supplementary groups/GID/UID to unprivileged skynet before exec; no recursive permission changes. CI smoke now reproduces root-owned mode-700 volume and checks UID 10001 plus persistence. CI runs 50234280909 and 50234274670 pending at first check. Retry the approved pilot only after green test; check live logs and actual commit metadata. No paid API/Telegram configured. External SYNTX review: private repo stays private; download selected sanitized files after reviewing contents; direct authenticated GitHub access and ZIP support not confirmed. No full repository disclosure to third party by assistant.


## Railway pilot — verified online, 2026-12-18
- Owner explicitly authorized server launch. Initial deploy crashed on SQLite mounted-volume ownership; fixed bootstrap and CI probe. CI run 50234438836 and 50234443861 passed on 2efc4f34f40fcaeb334945f1012d050b0c5bda3e (88 unit tests and root-owned volume/restart smoke).
- Applied corrected pinned source in Railway, retry deployment d9c974e7-86a8-43ba-9b32-7644578b835c. Actual Railway metadata reports 50493e491dceffce6071a776e7ca45a41659f123; compared against pinned SHA 2efc4f3 and confirmed only REVIEW_START_HERE.md differs. Railway status SUCCESS/Online, 1 running replica, 0 crashed; runtime log confirms volume mounted and Skynet runtime UID 10001, no errors in observed new deployment logs. This is first verified live server pilot, not long-duration reliability or production autonomy.
- Persistent 500 MB /data volume attached. No public domain/proxy, no provider credentials or Telegram configured; model spending remains disabled. Database persistence across recreation proven in CI, not yet independently exercised on live Railway. Last billing read showed trial $5 credit and $0 bill before corrected deployment; recheck usage. Main remains unchanged. Next: secure Telegram setup and model/provider sub-budget approval with live end-to-end verification; no automatic paid model activation.


## Independent audit Stage A checkpoint — 2026-12-18
- Confirmed owner restored repository privacy (private=true). Railway pilot online, one replica before edits; production configuration unchanged.
- Baseline 784547bcdc8de1cdd3885ba71911e791763c0ad6. External Astra audit read and evaluated in prior chat; response at research/INDEPENDENT_AUDIT_RESPONSE_2026-12-18.md. Separate branch audit/stage-a-reliability, draft PR #2 https://github.com/bramanproject/Skynet/pull/2, code+tests checkpoint 4c989da58d878e7a5a4e79034c5d93708f5d2b4f. CI 50242062687 completed SUCCESS: 103 unittest tests, Docker container/volume smoke SUCCESS. 13 new tests. Original engineering branch and main not changed in this cycle; no Railway deployment or spending changes.
- P0.1 Telegram durable cursor and bounded retry/dead-letter for failed updates; job enqueue idempotent. Handler effects and cursor advancement remain separate transactions, and inline acknowledgements may duplicate. P0.2 bounded lease recovery: fetch_url only, up to three claims, exponential backoff; model/unknown/legacy tasks dead-letter on ambiguous lease expiry, no paid-call replay. P1.1 bounded/validated Telegram responses. P1.2 atomic terminal job + persistent notification outbox, separate sender, five attempts/backoff, per-attempt fencing and current owner allowlist. Delivery is at-least-once; individual duplicate messages possible after lost provider ACK. Full results retrievable for owner jobs. New policy is conservative engineering default, not owner-approved irreversible-action policy.
- Next: review PR merge CI and integrate to engineering branch under deployment gate; unify documented unittest command; provider budget/alerts remain unresolved (local monthly guard already exists in baseline). Then versioned DB migration/integrity/backup-restore and source registry/cache/provenance, in parallel. Do not automatically enable model API or deploy this branch. Live Telegram and intellectual autonomy remain unverified. No ZIP updated.


## Stage A integration and Stage B recovery / acquisition — 2026-12-18
- All Stage A final docs/code CI at 76c194b passed (103 tests plus Docker). Fast-forwarded the engineering branch from 784547b to 76c194b, no main or Railway change. PR #2 was still open when immediately queried; branch contains its commits. Repository remains private; server was Online with one replica and no active issues at start of cycle.
- Database schema versions via PRAGMA user_version: v1 transactionally adopts legacy tables and additive columns; v2 adds research source registry and daily fetch reservations. Startup integrity and FK checks, refusal of newer versions, pre-migration verified SQLite online backup. Daily local copies include committed WAL; max 32 MiB per copy, free-space headroom 32 MiB, three daily + latest pre-migration retained, atomic no-overwrite publication, mode 0600. Restore to a new file only, no automatic replacement. CI run 50279857538 verified 109 tests, including six new recovery tests and Docker smoke. Actual live Railway restore and offsite encrypted backups remain unverified/unimplemented. Same-volume snapshots cannot protect against loss of the volume.
- Added independent no-model source acquisition, opt-in SKYNET_EVIDENCE_SOURCES (max five configured URLs, exact existing HTTPS host allowlist; no query/fragment/credentials); durable registry (max 30 historical sources), up to five source attempts/day, two per exact host/day, one per URL/day, daily idempotency. Same-host validated redirects, 200 KB response ceiling, supported textual content types, bounded HTML text extraction, normalized text max 12k, raw/text SHA256 and provenance, latest cached evidence and change timestamp. No discovery of unapproved URLs, paid model calls, outreach or sales. No conditional HTTP cache, no synthesis from cache yet. Research sources remain unset in current server; no real ingestion verified. Code/tests at 34401f1; combined CI 50280424159 was pending when checked. Seven additional source tests. New settings and limits are conservative engineering defaults, not permanent approved capacities.
- Official runner remains python -B -m unittest discover -s tests -v, documented in README_RUNTIME.md. Next: verify latest combined CI, review source quota/cache edge cases, add synthesis using cached evidence only when funded; prepare separate approved deployment and Telegram setup. Provider hard/actual spend gate remains open. No changes to live deployment, no API secrets, no external paid actions. No ZIP update.
