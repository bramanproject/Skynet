# SKYNET — Capability Evolution and External Service Operations

Status: architecture policy, not yet implemented in runtime.
Date: 2026-12-18.

## 1. Purpose

Skynet should accumulate durable capabilities instead of repeatedly rediscovering and rebuilding the same solution. When it encounters a missing capability, it should be able to research, propose, implement, test, document and version a reusable module. This is controlled self-improvement, not unrestricted self-modification of the live production process.

## 2. Four separate knowledge stores

1. **Capability registry** — durable inventory of tools, integrations, adapters, workflows, their versions, permissions, dependencies, owners, tests, known limits and last successful validation.
2. **Engineering knowledge base** — reusable implementation notes, decisions, API schemas, setup instructions, failure patterns and source provenance. Search before proposing a duplicate capability.
3. **Research evidence store** — dated facts, source URLs, retrieval time, content hash, confidence and expiry/refresh policy. Short-lived news belongs here, not in permanent engineering memory.
4. **Opportunity / capability backlog** — recurring unmet needs, frequency, expected value, implementation effort, security risk and next review date.

Transient news and low-value observations expire or are compacted. A fact is promoted to durable engineering knowledge only when it changes a decision, is repeatedly useful, documents a stable interface, or supports a shipped capability.

## 3. Capability gap lifecycle

1. Detect a repeated need or explicit owner goal.
2. Search the capability registry, engineering knowledge and backlog for an existing equivalent.
3. Write a capability proposal: problem, users/jobs affected, candidate providers, API/terms, data handled, cost, failure modes, permissions and acceptance tests.
4. Score value and recurrence against implementation cost, operational burden, legal/privacy/security risk and vendor lock-in.
5. Research authoritative documentation and record citations/provenance.
6. Generate a module in an isolated development workspace/branch. Never write directly into the running production workspace.
7. Add unit, integration, failure, quota, security and regression tests. Use synthetic credentials/data.
8. Run static checks and dependency/security review; pin versions and record software bill of materials where practical.
9. Produce a change proposal / pull request, release notes, rollback plan and updated capability registry.
10. Merge/deploy only after the applicable approval policy. High-risk permissions and any production access require owner approval.
11. Monitor health, usage, cost, errors and provider changes. Disable or roll back a capability that fails its SLO or security policy.

The system should not automatically grant a new module broader permissions merely because the model says they are necessary. Tools receive explicit, least-privilege scopes. Production deployment is separate from code generation.

## 4. Avoiding repeated work

Every capability has a stable identifier and semantic description, version, interface/schema, permissions, dependencies, test evidence, known limitations, source documentation and lifecycle status (proposed, sandboxed, reviewed, approved, active, deprecated, disabled).

Before creating a tool, the agent must query this registry and reuse a compatible active tool. Before retrying a failed implementation, it must search prior failure records and test logs. A change to an existing tool is versioned and regression-tested; old working behavior is not silently overwritten.

## 5. External service and account operations

Skynet may eventually discover and operate legitimate external services when a task requires them: developer platforms, cloud hosting, data providers, communication services, payment processors, exchanges or other business APIs.

The workflow is:

1. Discover candidates and compare function, jurisdiction/availability, terms, reputation, API support, data handling, cost and exit options.
2. Recommend one service and explain why it is needed.
3. Prepare a registration plan and identify the exact identity, contact, verification and billing information required.
4. Reuse an existing approved account where possible; avoid duplicate accounts.
5. Create or configure an account only through the provider's normal, permitted flow and only within the owner's delegated authority.
6. Store credentials/tokens in a secrets manager, not source files, logs, prompts or the project database. Prefer OAuth and scoped API tokens; rotate/revoke on compromise or end of need.
7. Verify the integration with a low-risk read-only request, then register the capability and operating limits.

### Identity, phone numbers and verification

- Use only phone numbers, SIM/eSIMs and virtual-number services lawfully obtained and permitted by the target provider's terms.
- A number must not be used to evade identity checks, regional restrictions, sanctions controls, anti-abuse systems, account limits or platform bans.
- Do not create fake identities or bulk accounts, impersonate people, or use disposable numbers where the provider prohibits them.
- If a provider requires the owner's personal identity, KYC, proof of address, biometric action or other legally attributable verification, pause and ask the owner to complete that step through the provider's secure flow. Do not ask for identity documents or one-time passwords in ordinary chat.
- For a dedicated business line, prefer a legitimate provider account owned by the business, with documented renewal, portability and cancellation rules.

### Payments and owner approval

All spending is deny-by-default. Skynet can research, compare, fill a draft checkout and request approval, but cannot charge a payment method until it receives an explicit, action-specific approval.

An approval record must include:
- exact merchant/service and account;
- business purpose and capability/task;
- exact amount and currency, including taxes/fees where known;
- one-time versus recurring charge, billing interval and maximum total commitment;
- renewal/cancellation date and refund terms;
- payment method identifier/token (never raw card data);
- scope, expiry and a unique approval ID.

Approval is single-use and bound to those details. Any change in merchant, amount, currency, recurrence, scope or terms invalidates the approval and requires a new one. A broad “yes, spend when needed” is not authorization.

Use provider-hosted checkout or a properly issued virtual/single-use card with a strict merchant and amount limit where supported. Never store full card numbers, CVV or banking passwords. Do not create or bind payment instruments without explicit owner approval and the issuer's permitted flow. Log the approval ID and transaction outcome, not sensitive payment credentials.

Recurring subscriptions require explicit approval of the renewal amount and period; the system must track renewal dates and request reapproval if price or terms change. The owner can revoke delegated access at any time.

## 6. Risk tiers and approval gates

- **Tier 0 — local/read-only:** research public pages, parse data, run deterministic local analysis. May run automatically within source quotas.
- **Tier 1 — reversible internal engineering:** create branches, write sandbox files, run isolated tests, draft PRs. May proceed automatically under fixed resource limits; never auto-merge production changes.
- **Tier 2 — account access / external state:** OAuth grants, account creation, phone-number rental, sending messages, publishing, changing account settings. Require explicit scoped owner approval unless a previously approved narrow delegation exists.
- **Tier 3 — financial/legal/high impact:** purchases, paid subscriptions, payment-card binding, exchange deposits/withdrawals/trades, bids, contracts, identity/KYC declarations, tax/legal submissions. Require fresh explicit approval for each concrete action; some actions remain owner-only.

No approval can override provider terms, applicable law, sanctions controls or security policy.

## 7. User-facing services as a future product

A future service marketplace/agency operated by Skynet could provision approved workflows for customers across categories (for example, data services, developer tooling, hosting or business integrations). This is a separate product capability, not an automatic consequence of being able to register accounts.

Before offering it, implement customer identity/consent, tenant isolation, per-customer credentials, billing and refunds, support, audit trails, abuse prevention, legal review, provider agreements, service-level monitoring and a clear human escalation path. Never pool or resell accounts in violation of provider terms. Each customer must own or explicitly authorize the relevant account and data access.

## 8. Initial implementation sequence

1. Add persistent capability registry and proposal/backlog schema.
2. Add knowledge promotion/expiry rules and duplicate-capability search.
3. Add isolated code-change workflow: branch, sandbox, tests, PR, rollback metadata; production merge remains gated.
4. Add service catalog and account-operation plan objects (no live registration yet).
5. Add approval ledger with one-time scoped approvals and expiry.
6. Add secrets-manager integration and scoped OAuth credential storage.
7. Add read-only provider adapters first; introduce writes/payments only after security review and explicit approvals.
8. Add monitoring, renewal reminders, cancellation workflow and audit exports.

## 9. Current reality

This document records intended architecture only. The current runtime does not yet self-modify, create external accounts, manage phone numbers, store OAuth credentials in a vault, prepare payment approvals, or make purchases. The current model tool loop only has the restricted public HTTPS `fetch_url` tool. No deployment is active.
