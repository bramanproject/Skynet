# Context continuity and recovery protocol

## Canonical source
The private GitHub repository `bramanproject/Skynet` is the source of truth. The active engineering branch is `reconcile/0.4.0-security-hardening-current`. Do not assume the chat transcript is complete or authoritative.

## Start of every work session / new chat
1. Open this file.
2. Read `STATUS.md`, `HANDOFF.md`, `NEXT_EXECUTION.md`, and the latest `CHAT_LOG/` entry.
3. Read `DECISIONS.md` before proposing a change that affects scope, budget, model routing, security, or owner effort.
4. Inspect the current branch HEAD and latest GitHub Actions result. Do not trust old commit SHAs or old status claims without checking.
5. Continue the first incomplete item in `NEXT_EXECUTION.md`; do not ask the owner to restate project context.

## End of every meaningful work session
1. Commit the actual code/docs changes to the active branch.
2. Update `STATUS.md` with verified facts only.
3. Update `HANDOFF.md` with current architecture, blockers, branch, exact HEAD, CI evidence, and owner constraints.
4. Update `NEXT_EXECUTION.md` with one ordered, actionable next step and deployment gates.
5. Append a dated `CHAT_LOG/YYYY-MM-DD.md` entry capturing owner requests, decisions, work completed, tests, unresolved issues, and next action.
6. Append new durable decisions to `DECISIONS.md`; do not overwrite history.
7. Read back changed files and verify commit SHA. If CI is pending, say pending; if it fails, record failure and fix it before claiming completion.

## Evidence labels
- Implemented: code exists in the repository.
- Tested: named test suite passed on a specific commit/CI run.
- Deployed: Railway reports a successful deployment.
- Connected: provider credentials and integration have been configured and verified.
- Running: health checks and runtime behavior have been observed.
- Revenue: actual received payments, not forecasts or pipeline.

Never use one label as a substitute for another.

## Chat handoff phrase
The owner can start a new chat and write: “Продолжай Skynet. Сначала прочитай CONTEXT_PROTOCOL.md, STATUS.md, HANDOFF.md, NEXT_EXECUTION.md и последний CHAT_LOG, затем продолжай следующую задачу. Ничего не начинай заново без проверки репозитория.”

## Future automation
After the runtime is deployed, implement append-only event capture and scheduled checkpoints from the server to Git (or a durable database plus Git export). Use atomic writes, commit signing or authenticated Git credentials, retention, backup verification, and failure alerts. Until that is implemented and tested, repository updates are performed explicitly by the executor at the end of each meaningful session; there is no continuous background transcript capture.
