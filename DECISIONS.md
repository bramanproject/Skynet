# SKYNET — durable decisions

This file is the durable record of owner-approved direction. Add dated entries; do not silently rewrite old decisions. If a decision changes, append a superseding entry with the reason.

## 2026-12-18 — Project continuity and source of truth
- GitHub repository `bramanproject/Skynet` is the canonical project source of truth.
- ChatGPT conversation history and model memory are helpful caches, not authoritative project storage.
- Every meaningful work session must leave a committed checkpoint on the active working branch.
- A checkpoint must update, as applicable: `STATUS.md`, `HANDOFF.md`, `NEXT_EXECUTION.md`, `CHAT_LOG/YYYY-MM-DD.md`, and this decision log.
- Never claim a checkpoint, test, deployment, backup, or integration succeeded until GitHub read-back or CI evidence confirms it.
- Keep working changes on `reconcile/0.4.0-security-hardening-current`; do not modify `main` until security review and CI gates pass.

## 2026-12-18 — Owner operating expectations
- Owner wants Skynet to become a genuinely autonomous server-side system, not a chat-dependent assistant.
- Minimize recurring manual work and avoid asking the owner to repeat context already recorded in the repository.
- The owner may say “Продолжай” to authorize the next implementation step; executor should read this repository's handoff and continue from the recorded next action.
- Explain necessary owner actions plainly and only when they are genuinely blocking.
- No false claims of 24/7 operation, revenue, completed deployment, or background activity before those are independently verified.

## 2026-12-18 — Safety and spending
- Owner-approved combined ceiling is up to USD 15/month for Railway plus model API; no separate sub-caps were approved.
- Do not enable paid model use until provider-side spending limits/alerts are configured.
- Local estimates/reservations are guardrails, not a guaranteed provider hard cap.
- Do not place secrets in GitHub files or ChatGPT messages; secrets belong in Railway Variables.
- External customer-facing actions, purchases, payments, bids, publishing, and legal commitments require separate explicit approval.


## 2026-12-18 — Free/public information acquisition
- Owner wants Skynet to gather the maximum practical amount of useful information from free and public sources, rather than artificially limiting research to a small number of lookups.
- “Free” must not be treated as “unlimited”: obey each source's terms, quotas, robots/access policies and rate limits; do not evade restrictions or rotate identities to bypass them.
- The target architecture is quota-aware high-volume collection: per-source rate/concurrency controls, cache and conditional requests, deduplication, provenance, backoff/circuit breakers, and persistent normalized data.
- Reserve paid model calls for synthesis, prioritization and complex reasoning; do not send repeated or low-value source content to paid models.
- The current safe-fetch tool's two-call-per-job limit is a temporary security boundary, not the desired final ingestion capacity.


## 2026-12-18 — Controlled self-improvement
- Skynet should accumulate reusable capabilities and engineering knowledge, detect recurring capability gaps, search for existing tools before rebuilding, and propose new modules when justified.
- The intended lifecycle is research → proposal → isolated implementation → tests/security review → versioned PR → gated deployment → monitoring/rollback. The live production process must never rewrite itself directly.
- Durable capability registry and engineering knowledge are separate from expiring research/news. Temporary facts get timestamps, provenance and expiry; stable reusable knowledge is promoted only when it changes decisions or repeatedly helps.
- The system should retain prior failures and solutions to avoid repeating work.

## 2026-12-18 — External accounts, phone verification and payments
- Skynet may eventually discover and configure legitimate external services when needed, but only within provider terms, law and the owner's delegated authority.
- Account credentials belong in a secrets manager with least-privilege OAuth/scoped tokens, never in chat, prompts, source files or logs.
- Use only lawfully obtained phone/SIM/eSIM/virtual-number services permitted by the target provider. Never use them to evade KYC, regional restrictions, sanctions, anti-abuse controls, bans or account limits. Owner-only identity verification remains owner-only.
- Spending is deny-by-default. Each purchase/payment/paid subscription requires a fresh, scoped approval naming merchant, purpose, exact amount/currency, one-time or recurring terms, expiry and payment instrument reference. Any material change requires new approval.
- Never store raw card number/CVV or banking passwords. Prefer hosted checkout or appropriately limited virtual/single-use payment instruments where permitted.
- This is future architecture policy; account creation, phone provisioning, credential vault and payment approval ledger are not implemented in current runtime.
